import tempfile, threading, unittest, http.client, json
from datetime import date
from pathlib import Path
from contextlib import closing
import os
os.environ.pop('RENDER',None)
os.environ.pop('DATABASE_URL',None)
import server, core, uuid, auth
PROFILE=str(uuid.uuid4())


class Checks(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr,core,'DB',core.DB)
        core.DB=Path(tmp.name)/'test.db'
        with closing(core.connect()) as db:
            core.init(db)
        auth.sessions[PROFILE]=({'name':'Саша','role':'client','owner':'A'},9999999999)
        auth.sessions['admin']=({'name':'Руководитель','role':'manager','owner':'admin'},9999999999)
        self.http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        threading.Thread(target=self.http.serve_forever,args=(0.02,),daemon=True).start()

    def call(self,path,data=None,key='admin',profile=PROFILE):
        with closing(http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5)) as c:
            c.request('GET' if data is None else 'POST','/api/v1/'+path,
                None if data is None else json.dumps(data),
                {'Content-Type':'application/json','X-Session':key if path.startswith('analytics') or not profile else profile})
            r=c.getresponse()
            return r.status,json.loads(r.read())

    def send(self,**changes):
        item=dict(author='Саша',requestId='A',serviceId=2,rating=5,comment='Быстро',completed=True)
        return self.call('feedback',dict(item,**changes))[0]

    def get(self,kind='real',day=None,key='admin'):
        day=day or str(date.today())
        return self.call(f'analytics/summary?start={day}&end={day}&type={kind}',key=key)

    def test_01_save(self):
        self.assertEqual(self.send(),201)
        self.assertEqual(self.get()[1]['reviews'][0]['comment'],'Быстро')

    def test_02_score(self):
        for v in [0,6,True,'4',2.5]:
            self.assertEqual(self.send(rating=v),400)
        self.assertEqual(self.get()[1]['count'],0)

    def test_03_service(self):
        self.assertEqual(self.send(serviceId=99),404)

    def test_04_duplicate(self):
        self.assertEqual([self.send(),self.send()],[201,409])
        self.assertEqual(self.get()[1]['count'],1)

    def test_05_summary(self):
        self.send()
        self.send(requestId='B',rating=3)
        code,v=self.get()
        self.assertEqual((code,v['count'],v['average'],v['scores']),(200,2,4,[0,0,1,0,1]))
        self.assertIsNone(self.get(day='2000-01-01')[1]['average'])

    def test_06_database(self):
        core.DB=core.DB.parent
        self.assertEqual(self.send(),503)
        self.assertEqual(self.get()[0],503)

    def test_07_demo(self):
        n=self.get('demo')[1]['count']
        self.assertEqual(self.send(demo=True),201)
        v=self.get('demo')[1]
        self.assertEqual((v['count'],v['reviews'][0]['comment']),(n+1,'Быстро'))
        self.assertEqual(self.get()[1]['count'],0)
        self.assertEqual(self.get('all')[1]['count'],n+1)

    def test_08_access(self):
        self.assertEqual(self.get(key='')[0],403)

    def test_09_confirmation(self):
        self.assertEqual(self.send(completed=False),400)

    def test_10_comment(self):
        self.assertEqual(self.send(comment='Я'*501),400)

    def test_11_owner(self):
        self.send()
        rid=self.call('mine')[1][0]['id']
        data=dict(id=rid,comment='Исправлено',rating=2)
        other=str(uuid.uuid4())
        auth.sessions[other]=({'name':'Б','role':'client','owner':'B'},9999999999)
        self.assertEqual(self.call('mine',profile=other)[1],[])
        for action in ('edit','delete'):
            self.assertEqual(self.call(action,data,key='',profile=other)[0],404)
        self.assertEqual(self.call('edit',data,key='')[0],200)
        self.assertEqual(self.get()[1]['average'],2)
        self.assertEqual(self.call('delete',data,key='')[0],200)
        self.assertEqual(self.get()[1]['count'],0)
        self.assertEqual(self.send(),409)

    def test_12_response(self):
        self.send()
        rid=self.call('mine')[1][0]['id']
        data=dict(id=rid,reply='Спасибо')
        self.assertEqual(self.call('reply',data,key='')[0],403)
        self.assertEqual(self.call('reply',data,profile='')[0],200)
        self.assertEqual(self.call('mine')[1][0]['reply'],'Спасибо')
        self.assertEqual(self.call('reply',dict(id=rid,reply=None),profile='')[0],200)
        self.assertIsNone(self.call('mine')[1][0]['reply'])
        self.assertEqual(self.call('delete',data,profile='')[0],200)
        self.assertEqual(self.call('mine')[1],[])


if __name__=='__main__':
    unittest.main(verbosity=2)


