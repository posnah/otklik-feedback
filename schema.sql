CREATE TABLE IF NOT EXISTS service(
 service_id INTEGER PRIMARY KEY, name TEXT NOT NULL, active INTEGER DEFAULT 1 NOT NULL
);
INSERT OR IGNORE INTO service(service_id,name) VALUES
 (1,'Консультация'),(2,'Выдача заказа'),(3,'Доставка'),(4,'Возврат товара');
CREATE TABLE IF NOT EXISTS feedback(
 feedback_id INTEGER PRIMARY KEY, request_id TEXT UNIQUE NOT NULL,
 service_id INTEGER NOT NULL REFERENCES service(service_id),
 rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
 category TEXT NOT NULL, comment TEXT NOT NULL, created_at TEXT NOT NULL,
 demo INTEGER NOT NULL DEFAULT 0 CHECK(demo IN (0,1)),
 owner TEXT, author TEXT, reply TEXT, edited TEXT, deleted INTEGER NOT NULL DEFAULT 0
);
