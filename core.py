from datetime import datetime, date, timedelta
from pathlib import Path
import sqlite3, os

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'reviews.db'


def connect():
    if os.getenv('DATABASE_URL'):
        from postgres import Database
        return Database(os.environ['DATABASE_URL'])
    if os.getenv('RENDER'):
        raise RuntimeError('Set DATABASE_URL')
    db = sqlite3.connect(DB, timeout=3)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db


def init(db):
    db.executescript((ROOT / 'schema.sql').read_text('utf8'))
    with db:
        if 'demo' not in [r['name'] for r in db.execute('PRAGMA table_info(feedback)')]:
            db.execute('ALTER TABLE feedback ADD COLUMN demo INTEGER NOT NULL DEFAULT 0')
        columns={r['name'] for r in db.execute('PRAGMA table_info(feedback)')}
        for field in ('owner TEXT','author TEXT','reply TEXT','edited TEXT','deleted INTEGER NOT NULL DEFAULT 0'):
            if field.split()[0] not in columns:
                db.execute('ALTER TABLE feedback ADD COLUMN '+field)
        db.execute('CREATE INDEX IF NOT EXISTS by_date ON feedback(created_at)')
        db.execute('CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY)')
        if db.execute("INSERT OR IGNORE INTO settings VALUES ('demo_v1')").rowcount:
            samples = [
                (1,5,'Помогли выбрать подходящий тариф.'),
                (3,4,'Курьер заранее позвонил.'),
                (2,3,'Ждал у стойки около пятнадцати минут.'),
                (1,5,'Объяснили, как оформить возврат.'),
                (4,2,'Пришлось дважды заполнять заявление.'),
                (3,5,'Всё привезли вовремя.'),
                (2,4,'Быстро нашли заказ.'),
                (1,5,'Понятно ответили на все вопросы.')]
            for i,(sid,score,note) in enumerate(samples):
                when = datetime.now() - timedelta(hours=5 + (len(samples)-i-1)*19)
                db.execute("""INSERT INTO feedback
                    (request_id,service_id,rating,category,comment,created_at,demo)
                    VALUES (?,?,?,'Демо',?,?,1)""",
                    (f'seed-{i}',sid,score,note,when.isoformat(timespec='seconds')))


def save(db, data, owner):
    if not isinstance(data,dict):
        return 400, 'Ожидается объект JSON.'
    name=data.get('author','')
    if not isinstance(name,str) or not 1<=len(name.strip())<=40:
        return 400,'Введите имя длиной до 40 символов.'
    rid, sid = data.get('requestId'), data.get('serviceId')
    rating, note = data.get('rating'), data.get('comment','')
    demo = data.get('demo', False)
    if not isinstance(rid,str) or not 1 <= len(rid.strip()) <= 100:
        return 400, 'Проверьте номер запроса.'
    if type(demo) is not bool or data.get('completed') is not True:
        return 400, 'Подтвердите, что услуга оказана.'
    if type(sid) is not int or not 1 <= sid <= 2147483647:
        return 400, 'Выберите услугу.'
    if type(rating) is not int or not 1 <= rating <= 5:
        return 400, 'Выберите целую оценку от 1 до 5.'
    if not isinstance(note,str) or len(note)>500:
        return 400, 'Комментарий должен содержать не более 500 символов.'
    with db:
        if not db.execute('SELECT 1 FROM service WHERE service_id=? AND active=1',(sid,)).fetchone():
            return 404, 'Такой услуги нет в справочнике.'
        row = db.execute("""INSERT INTO feedback
            (request_id,service_id,rating,category,comment,created_at,demo,owner,author)
            VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(request_id) DO NOTHING RETURNING feedback_id""",
            (rid,sid,rating,'Демо' if demo else 'Обслуживание',note.strip(),
             datetime.now().isoformat(timespec='seconds'),int(demo),owner,name.strip()))
        result=row.fetchone()
    if not result:
        return 409, 'Запрос уже обработан. Повторная запись не создана.'
    return 201, {'id':result['feedback_id']}


def summary(db,q):
    try:
        start,end = [date.fromisoformat(q[k]) for k in ('start','end')]
    except (ValueError, KeyError):
        return 400,'Выберите обе даты.'
    kind = q.get('type','all')
    if start>end or kind not in ('all','demo','real'):
        return 400,'Проверьте период и тип отзывов.'
    where=' WHERE deleted=0 AND created_at >= ? AND created_at <= ?'
    params=[str(start),str(end)+'T23:59:59.999999']
    if kind!='all':
        where+=' AND demo=?'
        params.append(int(kind=='demo'))
    db.execute('BEGIN')
    scores=[0]*5
    for group in db.execute('SELECT rating,COUNT(*) AS n FROM feedback'+where+' GROUP BY rating',params):
        scores[group['rating']-1]=group['n']
    total=sum(scores)
    avg=round(sum(i*n for i,n in enumerate(scores,1))/total,2) if total else None
    rows=db.execute("""SELECT f.feedback_id AS id, s.name, f.rating, f.comment, f.demo, f.created_at, f.author, f.reply, f.edited
        FROM feedback f JOIN service s USING(service_id)"""+where+
        ' ORDER BY created_at DESC, feedback_id DESC',params)
    return 200,dict(count=total,average=avg,scores=scores,reviews=[dict(r) for r in rows])


def mine(db,owner):
    rows=db.execute("""SELECT f.feedback_id AS id,s.name,f.rating,f.comment,f.demo,
        f.created_at,f.reply,f.edited,f.author FROM feedback f JOIN service s USING(service_id)
        WHERE owner=? AND deleted=0 ORDER BY feedback_id DESC""",(owner,))
    return 200,[dict(r) for r in rows]


def change(db,action,data,owner,manager):
    if not isinstance(data,dict) or type(data.get('id')) is not int or not 0<data['id']<2**63:
        return 400,'Выберите отзыв.'
    rid=data['id']
    with db:
        if action=='reply':
            if not manager:
                return 403,'Ответ доступен только руководителю.'
            reply=data.get('reply')
            if reply is not None and (not isinstance(reply,str) or not 1<=len(reply.strip())<=1000):
                return 400,'Введите ответ до 1000 символов.'
            cursor=db.execute('UPDATE feedback SET reply=? WHERE feedback_id=? AND deleted=0',
                              (reply.strip() if reply else None,rid))
        elif action=='edit':
            rating,note=data.get('rating'),data.get('comment')
            if type(rating) is not int or not 1<=rating<=5 or not isinstance(note,str) or len(note)>500:
                return 400,'Выберите оценку от 1 до 5 и проверьте длину комментария.'
            cursor=db.execute("""UPDATE feedback SET rating=?,comment=?,edited=?
                WHERE feedback_id=? AND owner=? AND deleted=0""",
                (rating,note.strip(),datetime.now().isoformat(timespec='seconds'),rid,owner))
        elif action=='delete':
            # Keep the request ID so a delayed retry cannot restore a deleted review.
            cursor=db.execute("""UPDATE feedback SET deleted=1,author=NULL,owner=NULL,
                         reply=NULL,comment='' WHERE feedback_id=? AND deleted=0 AND (owner=? OR ?)""",
                         (rid,owner,manager))
        else:
            return 404,'Нет такого действия.'
    if not cursor.rowcount:
        return 404,'Отзыв удалён или недоступен. Обновите список.'
    return 200,{'ok':True}

