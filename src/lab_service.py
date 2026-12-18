"""Bounded HTTP workload. Optional startup-only fault profiles emulate incidents in an isolated lab.
No host stress, fault-control endpoint, arbitrary allocation or external infrastructure mutation.
"""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, time, os, hmac, sqlite3, threading
from urllib.parse import urlsplit

SCENARIOS=('NORMAL', 'INC001', 'INC002', 'INC003', 'INC004', 'INC005', 'INC006')

def make_handler(token, scenario='NORMAL'):
    if len(token)<20: raise ValueError('lab observation token too short')
    if scenario not in SCENARIOS: raise ValueError('unknown bounded scenario')
    db=sqlite3.connect(':memory:',check_same_thread=False)
    db.execute('create table products(id integer primary key, price integer)')
    db.executemany('insert into products values (?,?)',[(i,100+i) for i in range(1,101)])
    pool=threading.BoundedSemaphore(1)
    if scenario=='INC001': pool.acquire()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def reply(self,code,body):
            data=json.dumps(body).encode(); self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
        def do_GET(self):
            if not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+token): return self.reply(401,{'error':'unauthorized'})
            p=urlsplit(self.path); start=time.perf_counter_ns()
            if p.query: return self.reply(400,{'error':'query not supported'})
            if p.path not in ('/health','/catalog','/cart-preview'):return self.reply(404,{'error':'not found'})
            counters=dict(pool_rejections=0,work_count=0,allocation_refusals=0,quota_refusals=0,health_fail=0)
            code=200;result={}
            if scenario=='INC004': code=503; counters['health_fail']=1
            elif not pool.acquire(blocking=False): code=503;counters['pool_rejections']=1
            else:
                try:
                    # Fixed logical quotas; never allocate large buffers or fill storage.
                    if scenario=='INC003' and p.path!='/health':code=503;counters['allocation_refusals']=1
                    elif scenario=='INC006' and p.path=='/cart-preview':code=507;counters['quota_refusals']=1
                    else:
                        if scenario=='INC002':
                            sum(i*i for i in range(12000));counters['work_count']=1
                        if scenario=='INC005':
                            db.execute('select sum(a.price*b.price) from products a cross join products b cross join products c where c.id<=4').fetchone()
                        if p.path=='/health': result={'status':'ok'}
                        elif p.path=='/catalog': result={'count':db.execute('select count(*) from products').fetchone()[0]}
                        else: result={'total':db.execute('select sum(price) from products where id in (1,2,3)').fetchone()[0]}
                finally:pool.release()
            self.reply(code,{**result,**counters,'service_ms':(time.perf_counter_ns()-start)/1e6})
        def do_POST(self): self.reply(405,{'error':'read only'})
    Handler.close_workload=staticmethod(db.close)
    return Handler

if __name__=='__main__':
    handler=make_handler(os.environ['P05_LAB_OBSERVATION_TOKEN'],os.getenv('P05_LAB_SCENARIO','NORMAL'))
    try:
        with HTTPServer(('0.0.0.0',8080),handler) as server: server.serve_forever()
    finally:handler.close_workload()
