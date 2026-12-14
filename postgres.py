"""PostgreSQL connection with the small subset of SQLite's API used by the app."""
import psycopg
from psycopg.rows import dict_row
import sqlite3

class Database:
    def __init__(self,url):
        self.conn=psycopg.connect(url,row_factory=dict_row,connect_timeout=8,autocommit=True)
    def close(self):
        self.conn.close()
    def __enter__(self):
        self.tx=self.conn.transaction()
        self.tx.__enter__()
        return self
    def __exit__(self,*args):
        return self.tx.__exit__(*args)
    def executescript(self,script):
        script=script.replace('feedback_id INTEGER PRIMARY KEY','feedback_id SERIAL PRIMARY KEY')
        with self:
            for stmt in script.split(';'):
                if stmt.strip():
                    self.execute(stmt.strip())
    def execute(self,sql,params=()):
        if sql.startswith('INSERT OR IGNORE'):
            sql=sql.replace('INSERT OR IGNORE','INSERT')+' ON CONFLICT DO NOTHING'
        if sql.startswith('PRAGMA table_info'):
            sql="SELECT column_name AS name FROM information_schema.columns WHERE table_name='feedback'"
        if sql=='BEGIN':
            sql='BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY'
        try:
            return self.conn.execute(sql.replace('?', '%s').replace(' BLOB',' BYTEA'),params)
        except psycopg.IntegrityError as exc:
            raise sqlite3.IntegrityError from exc
        except psycopg.Error as exc:
            raise sqlite3.OperationalError from exc

