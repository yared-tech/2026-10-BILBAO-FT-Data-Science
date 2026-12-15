CREATE TABLE IF NOT EXISTS pasageros (
    passenger_id INTEGER PRIMARY KEY,
    survived SMALLINT,
    pclass SMALLINT,
    sex TEXT,
    age REAL,
    fare REAL,
    embarked TEXT
);
