import json, secrets, sqlite3, webbrowser, sys
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qsl
import core, auth, os

URL = 'http://127.0.0.1:8080/'
FILES={'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),
       '/style.css':('style.css','text/css')}


class Handler(BaseHTTPRequestHandler):
    timeout=10

    def route(self):
        u=urlsplit(self.path)
        if u.path=='/health':
            return 200,{'ok':True}
        if self.command=='GET' and u.path in FILES:
            name,mime=FILES[u.path]
            return 200,(core.ROOT/name).read_bytes(),mime
        token=self.headers.get('X-Session','')
        account=auth.current(token)
        manager=bool(account and account['role']=='manager')
        owner=account['owner'] if account and not manager else None
        if u.path=='/api/v1/me':
            return 200,({k:account[k] for k in ('name','role')} if account else {})
        if self.command=='POST' and u.path in ('/api/v1/register','/api/v1/login','/api/v1/logout'):
            if self.headers.get_content_type()!='application/json':
                return 415,'Нужен JSON.'
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=16384:
                return 400,'Проверьте размер запроса.'
            return auth.handle(u.path.split('/')[-1],json.loads(self.rfile.read(n)),token)
        if self.command=='GET' and u.path=='/api/v1/public-feedback':
            with closing(core.connect()) as db:
                return 200,core.public_reviews(db)
        if self.command=='GET' and u.path=='/api/v1/mine':
            if not owner:
                return 401,'Войдите как клиент.'
            with closing(core.connect()) as db:
                return core.mine(db,owner)
        if self.command=='POST' and u.path in ('/api/v1/feedback','/api/v1/edit','/api/v1/delete','/api/v1/reply'):
            if not owner and not manager:
                return 401,'Войдите как клиент.'
            if self.headers.get_content_type()!='application/json':
                return 415,'Нужен формат JSON.'
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=16384:
                return 400,'Проверьте размер запроса.'
            data=json.loads(self.rfile.read(n))
            with closing(core.connect()) as db:
                if u.path=='/api/v1/feedback':
                    if not owner:
                        return 401,'Войдите как клиент.'
                    if isinstance(data,dict): data["author"]=account["name"]
                    return core.save(db,data,owner)
                return core.change(db,u.path.split('/')[-1],data,owner,manager)
        if self.command=='GET' and u.path=='/api/v1/services':
            with closing(core.connect()) as db:
                rows=db.execute('SELECT service_id AS id,name FROM service WHERE active=1 ORDER BY service_id')
                return 200,[dict(r) for r in rows]
        if self.command=='GET' and u.path=='/api/v1/analytics/summary':
            if not manager:
                return 403,'Войдите как руководитель.'
            with closing(core.connect()) as db:
                return core.summary(db,dict(parse_qsl(u.query)))
        return 404,'Страница не найдена.'

    def do_GET(self):
        try:
            result=self.route()
        except sqlite3.Error as exc:
            code=getattr(exc.__cause__, 'sqlstate', None)
            print('Database error:',type(exc).__name__,code,flush=True)
            result=503,'База данных недоступна. Повторите запрос чуть позже.'
            if code and code.startswith(('22','23','42')):
                result=500,'Ошибка обработки данных. Попробуйте позже.'
        except ConnectionError:
            result=503,'База данных недоступна. Повторите запрос чуть позже.'
        except (ValueError, RecursionError):
            result=400,'Не удалось прочитать запрос.'
        except Exception:
            result=500,'Ошибка сервера. Повторите запрос.'
        status,value,*mime=result
        if not mime:
            value=json.dumps(value if status<400 else {'error':value},ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',(mime or ['application/json'])[0]+'; charset=utf-8')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(value)))
        self.end_headers()
        self.wfile.write(value)

    do_POST=do_GET


if __name__=='__main__':
    try:
        http=ThreadingHTTPServer(('0.0.0.0' if os.getenv('PORT') else '127.0.0.1',int(os.getenv('PORT','8080'))),Handler)
    except OSError:
        print('Порт 8080 занят. Проверьте уже открытое окно сервера.')
        sys.exit(1)
    with http:
        with closing(core.connect()) as db:
            core.init(db)
            auth.init(db)
            if os.getenv('DATABASE_URL'):
                # Only this startup connection sees the temporary copy.
                db.execute('CREATE TEMP TABLE feedback (LIKE public.feedback INCLUDING INDEXES)')
                db.execute('ALTER TABLE feedback ALTER COLUMN feedback_id ADD GENERATED ALWAYS AS IDENTITY, ALTER COLUMN deleted SET DEFAULT 0')
                for i in (0,1):
                    sample=dict(requestId=str(i),author='Check',serviceId=1,
                                rating=4,comment='check',completed=True,demo=bool(i))
                    status,body=core.save(db,sample,'check')
                    if status!=201 or core.save(db,sample,'check')[0]!=409:
                        raise RuntimeError('Feedback insert check failed')
                if sorted(r['demo'] for r in core.mine(db,'check')[1])!=[0,1]:
                    raise RuntimeError('Feedback read check failed')
                print('Postgres feedback check passed: regular, demo, duplicates, read',flush=True)
        print('ОТКЛИК',URL,'\nДанные для входа в файле «Вход руководителя.txt» рядом с программой.\nНе закрывайте это окно.',flush=True)
        if '--no-browser' not in sys.argv:
            webbrowser.open(URL)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass

