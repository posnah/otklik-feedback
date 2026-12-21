import secrets, hashlib, time, sqlite3
from pathlib import Path
import core, os

sessions={}

def digest(password,salt):
    return hashlib.pbkdf2_hmac('sha256',password.encode(),salt,600000)

def init(db):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS accounts(
            login TEXT PRIMARY KEY, name TEXT NOT NULL, salt BLOB NOT NULL,
            hash BLOB NOT NULL, role TEXT NOT NULL, owner TEXT UNIQUE NOT NULL)""")
        password=os.getenv('ADMIN_PASSWORD')
        manager=db.execute("SELECT salt,hash FROM accounts WHERE login='admin' AND role='manager'").fetchone()
        if manager:
            # Render manages the site password independently of database credentials.
            if os.getenv('RENDER') and password and not secrets.compare_digest(
                    manager['hash'], digest(password,manager['salt'])):
                if not 6 <= len(password) <= 128:
                    raise ValueError('Check ADMIN_PASSWORD length')
                salt=secrets.token_bytes(16)
                db.execute("UPDATE accounts SET salt=?,hash=? WHERE login='admin' AND role='manager'",
                           (salt,digest(password,salt)))
        else:
            if not password and os.getenv('DATABASE_URL'):
                raise RuntimeError('Set ADMIN_PASSWORD')
            password=password or secrets.token_urlsafe(12)
            salt=secrets.token_bytes(16)
            db.execute("INSERT INTO accounts VALUES ('admin','Руководитель',?,?,'manager','admin')",
                       (salt,digest(password,salt)))
            if os.getenv('ADMIN_PASSWORD'):
                return
            path=core.DB.parent/'Вход руководителя.txt'
            path.write_text('Логин: admin\nПароль: '+password+'\n','utf8')

def current(token):
    account,expiry=sessions.get(token,(None,0))
    if time.time()>expiry:
        sessions.pop(token,None)
        return None
    return account

def handle(action,data,token):
    if action=='logout':
        sessions.pop(token,None)
        return 200,{'ok':True}
    if not isinstance(data,dict):
        return 400,'Проверьте форму.'
    name,password=data.get('login'),data.get('password')
    if not isinstance(name,str) or not 1<=len(name.strip())<=40 or not isinstance(password,str) or not 6<=len(password)<=128:
        return 400,'Укажите логин и пароль от 6 до 128 символов.'
    name=name.strip()
    login=name.casefold()
    from contextlib import closing
    with closing(core.connect()) as db:
        if action=='register':
            salt=secrets.token_bytes(16)
            owner=secrets.token_hex(32)
            old=None
            try:
                with db:
                    db.execute("INSERT INTO accounts VALUES (?,?,?,?,'client',?)",
                               (login,name,salt,digest(password,salt),owner))
                    if isinstance(old,str) and len(old)==36:
                        db.execute("UPDATE feedback SET owner=? WHERE owner=? AND author=?",
                                   (owner,hashlib.sha256(old.encode()).hexdigest(),name))
            except sqlite3.IntegrityError:
                return 409,'Логин занят. Войдите с паролем или выберите другое имя.'
        row=db.execute('SELECT * FROM accounts WHERE login=?',(login,)).fetchone()
        if not row or not secrets.compare_digest(row['hash'],digest(password,row['salt'])):
            return 401,'Неверный логин или пароль.'
        profile={k:row[k] for k in ('name','role','owner')}
    sessions.pop(token,None)
    sid=secrets.token_urlsafe(32)
    sessions[sid]=(profile,time.time()+43200)
    return 200,dict(name=profile['name'],role=profile['role'],token=sid)
