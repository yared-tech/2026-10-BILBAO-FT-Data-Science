import os
import time
import random
import numpy as np
import torch
import gymnasium as gym
from pettingzoo.classic import connect_four_v3
from sb3_contrib import MaskablePPO
from stable_baselines3.common.utils import get_schedule_fn

try:
    from IPython.display import clear_output
except ImportError:
    clear_output = None


def _estimar_valor(modelo, observacion):
    """Obtiene la recompensa futura esperada V(s) segun la red Critico del modelo."""
    obs_tensor, _ = modelo.policy.obs_to_tensor(observacion)
    with torch.no_grad():
        valor = modelo.policy.predict_values(obs_tensor)
    return float(valor.item())


class RingDeEntrenamiento(gym.Env):
    """Adaptador Gymnasium sobre connect_four_v3 de PettingZoo."""

    def __init__(self, funcion_sparring, funcion_recompensa=None, alternar_turno=True):
        super().__init__()
        self.env = connect_four_v3.env()
        self.lista_sparrings = (
            [funcion_sparring] if callable(funcion_sparring) else list(funcion_sparring)
        )
        self.funcion_recompensa = funcion_recompensa
        self.alternar_turno = alternar_turno

        self.id_agente = "player_0"
        self.sparring_actual = self.lista_sparrings[0]

        self.env.reset()
        self.action_space = self.env.action_space("player_0")
        self.observation_space = self.env.observation_space("player_0")["observation"]

    def _ejecutar_turno_sparring(self):
        obs_rival, _, terminado, truncado, _ = self.env.last()
        if not (terminado or truncado):
            mascara = obs_rival["action_mask"]
            tablero_2d = obs_rival["observation"][:, :, 0] - obs_rival["observation"][:, :, 1]
            accion_rival = int(self.sparring_actual(tablero_2d, mascara))
            self.env.step(accion_rival)

    def action_masks(self):
        mascara = self.env.observe(self.id_agente)["action_mask"]
        return mascara if mascara.sum() > 0 else np.ones(7, dtype=np.int8)

    def reset(self, seed=None, options=None):
        self.env.reset(seed=seed)
        self.sparring_actual = random.choice(self.lista_sparrings)

        if self.alternar_turno and random.random() < 0.5:
            self.id_agente = "player_1"
            self._ejecutar_turno_sparring()
        else:
            self.id_agente = "player_0"

        obs_inicial = self.env.observe(self.id_agente)["observation"]
        return obs_inicial, {"jugador": self.id_agente}

    def step(self, action):
        action = int(action)
        # 1. Turno del modelo y calculo inmediato de la recompensa asociada a su accion
        self.env.step(action)
        _, _, terminado, truncado, _ = self.env.last()
        obs_tras_jugada = self.env.observe(self.id_agente)["observation"]

        recompensa_extra = 0.0
        if self.funcion_recompensa is not None:
            tablero_2d = obs_tras_jugada[:, :, 0] - obs_tras_jugada[:, :, 1]
            recompensa_extra = float(self.funcion_recompensa(tablero_2d, action))

        # 2. Respuesta del Sparring si la partida no ha terminado
        if not (terminado or truncado):
            self._ejecutar_turno_sparring()
            _, _, terminado, truncado, _ = self.env.last()

        # 3. Recompensa oficial (+1 victoria, -1 derrota, 0 empate o en curso) + extra del turno
        resultado_oficial = float(self.env.rewards[self.id_agente])
        recompensa_final = resultado_oficial + recompensa_extra

        obs_final = self.env.observe(self.id_agente)["observation"]
        info = {"resultado_oficial": resultado_oficial}
        return obs_final, recompensa_final, terminado, truncado, info


def obtener_modelo(ruta_guardado, entorno, configuracion):
    """Carga un modelo existente actualizando sus hiperparametros, o crea uno desde cero."""
    if os.path.exists(ruta_guardado):
        print(f"Cargando modelo existente ({ruta_guardado}) para continuar el entrenamiento...")
        modelo = MaskablePPO.load(ruta_guardado, env=entorno)
        if "learning_rate" in configuracion:
            lr = configuracion["learning_rate"]
            modelo.learning_rate = lr
            modelo.lr_schedule = get_schedule_fn(lr)
        if "gamma" in configuracion:
            modelo.gamma = configuracion["gamma"]
        if "ent_coef" in configuracion:
            modelo.ent_coef = configuracion["ent_coef"]
    else:
        print("Creando nuevo modelo MaskablePPO desde cero...")
        modelo = MaskablePPO(
            "MlpPolicy",
            entorno,
            n_steps=1024,
            verbose=0,
            **configuracion,
        )
    return modelo


def cargar_sparring_zip(ruta_zip, determinista=False):
    """Convierte un archivo .zip de MaskablePPO en una funcion sparring compatible."""
    if not os.path.exists(ruta_zip):
        raise FileNotFoundError(f"No se encontro el archivo: {ruta_zip}")

    modelo_rival = MaskablePPO.load(ruta_zip)

    def sparring_modelo(tablero_2d, mascara_legal):
        canal_propio = (tablero_2d == 1).astype(np.int8)
        canal_enemigo = (tablero_2d == -1).astype(np.int8)
        obs_3d = np.stack([canal_propio, canal_enemigo], axis=-1)
        accion, _ = modelo_rival.predict(
            obs_3d, action_masks=mascara_legal, deterministic=determinista
        )
        return int(accion)

    sparring_modelo.__name__ = os.path.splitext(os.path.basename(ruta_zip))[0]
    return sparring_modelo


def evaluar_modelo(
    ruta_modelo,
    funcion_sparring,
    funcion_recompensa=None,
    partidas=100,
    determinista=False,
):
    """Evalua tasa de victoria y compara recompensa esperada frente a recompensa obtenida."""
    entorno_eval = RingDeEntrenamiento(
        funcion_sparring=funcion_sparring,
        funcion_recompensa=funcion_recompensa,
        alternar_turno=True,
    )
    modelo_eval = MaskablePPO.load(ruta_modelo)
    nombre_modelo = os.path.splitext(os.path.basename(ruta_modelo))[0]

    victorias, derrotas, empates = 0, 0, 0
    suma_esperada = 0.0
    suma_obtenida = 0.0

    for _ in range(partidas):
        estado, _ = entorno_eval.reset()
        suma_esperada += _estimar_valor(modelo_eval, estado)
        recompensa_partida = 0.0
        juego_terminado = False

        while not juego_terminado:
            columnas_validas = entorno_eval.action_masks()
            accion_modelo, _ = modelo_eval.predict(
                estado, action_masks=columnas_validas, deterministic=determinista
            )
            estado, recompensa, terminado, truncado, info = entorno_eval.step(accion_modelo)
            recompensa_partida += recompensa
            juego_terminado = terminado or truncado

        suma_obtenida += recompensa_partida
        resultado = info["resultado_oficial"]
        if resultado == 1.0:
            victorias += 1
        elif resultado == -1.0:
            derrotas += 1
        else:
            empates += 1

    nombre_rival = (
        funcion_sparring.__name__
        if callable(funcion_sparring)
        else str([f.__name__ for f in funcion_sparring])
    )
    print(f"\n--- METRICAS DE EVALUACION ({nombre_modelo} vs {nombre_rival}) ---")
    print(f"Tasa de Victoria (Winrate) de {nombre_modelo}: {(victorias / partidas) * 100:.1f}%")
    print(f"Derrotas:  {derrotas}")
    print(f"Empates:   {empates}")
    print(f"Recompensa media esperada: {suma_esperada / partidas:+.2f}")
    print(f"Recompensa media obtenida: {suma_obtenida / partidas:+.2f}")
    print("------------------------------------------------------")


def mostrar_partida(
    ruta_modelo,
    funcion_sparring,
    funcion_recompensa=None,
    pausa=0.5,
    determinista=False,
):
    """Reproduce una partida turno a turno mostrando recompensas en vivo."""
    env = connect_four_v3.env()
    env.reset()

    lista_sparrings = (
        [funcion_sparring] if callable(funcion_sparring) else list(funcion_sparring)
    )
    sparring = random.choice(lista_sparrings)

    modelo = MaskablePPO.load(ruta_modelo)
    nombre_modelo = os.path.splitext(os.path.basename(ruta_modelo))[0]
    nombre_rival = sparring.__name__

    id_modelo = random.choice(["player_0", "player_1"])
    simbolos = {1: "🔴", -1: "🟡", 0: "⚪"}

    turno = 0
    recompensa_acumulada = 0.0
    esperada_inicial = None
    terminado = False
    truncado = False

    while not (terminado or truncado):
        agente_actual = env.agent_selection
        obs, _, terminado, truncado, _ = env.last()
        if terminado or truncado:
            break

        if agente_actual == id_modelo:
            if esperada_inicial is None:
                esperada_inicial = _estimar_valor(modelo, obs["observation"])

            accion, _ = modelo.predict(
                obs["observation"],
                action_masks=obs["action_mask"],
                deterministic=determinista,
            )
            accion = int(accion)
            autor = f"{nombre_modelo} (🔴)"
            env.step(accion)

            if funcion_recompensa is not None:
                obs_tras_jugada = env.observe(id_modelo)["observation"]
                tablero_2d = obs_tras_jugada[:, :, 0] - obs_tras_jugada[:, :, 1]
                recompensa_acumulada += float(funcion_recompensa(tablero_2d, accion))
        else:
            tablero_2d = obs["observation"][:, :, 0] - obs["observation"][:, :, 1]
            accion = int(sparring(tablero_2d, obs["action_mask"]))
            autor = f"{nombre_rival} (🟡)"
            env.step(accion)

        turno += 1
        _, _, terminado, truncado, _ = env.last()
        obs_modelo = env.observe(id_modelo)["observation"]
        tablero_vista = obs_modelo[:, :, 0] - obs_modelo[:, :, 1]

        if terminado or truncado:
            recompensa_acumulada += float(env.rewards[id_modelo])
            esperada_futura = 0.0
        else:
            esperada_futura = _estimar_valor(modelo, obs_modelo)

        if clear_output is not None:
            clear_output(wait=True)
        else:
            os.system("cls" if os.name == "nt" else "clear")

        print(f"{nombre_modelo}: 🔴 | {nombre_rival}: 🟡")
        print(f"Turno {turno} -> {autor} juega en columna {accion}")
        print(
            f"Recompensa futura esperada: {esperada_futura:+.2f} | "
            f"Recompensa acumulada: {recompensa_acumulada:+.2f}\n"
        )
        print("  0  1  2  3  4  5  6")
        for fila in tablero_vista:
            print(" " + " ".join(simbolos[int(celda)] for celda in fila))

        if not (terminado or truncado):
            time.sleep(pausa)

    res = float(env.rewards[id_modelo])
    if res == 1.0:
        print(f"\nGanador: {nombre_modelo} (🔴)")
    elif res == -1.0:
        print(f"\nGanador: {nombre_rival} (🟡)")
    else:
        print("\nResultado: Empate")

    if esperada_inicial is not None:
        print(
            f"Recompensa esperada (inicio): {esperada_inicial:+.2f} | "
            f"Recompensa final obtenida: {recompensa_acumulada:+.2f}"
        )