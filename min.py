"""CINEVERSE: এক ফাইলে Telegram Mini App + Bot + Admin Panel।
pip install aiohttp
BOT_TOKEN=... BASE_URL=https://your-domain python main.py
"""
import asyncio, hashlib, hmac, json, os, sqlite3, time
from urllib.parse import parse_qsl
from aiohttp import web, ClientSession, ClientTimeout

TOKEN = os.getenv("BOT_TOKEN", "9101628047:AAEYzCQGO9M566rnUnTp-wHdTbWVTVbDav4")
BASE_URL = os.getenv("BASE_URL", "").rstrip("/")
ADMIN_ID = 8140168729
FIELDS = ["title", "category", "year", "description", "poster", "video"]

db = sqlite3.connect(os.getenv("DB_PATH", "cineverse.db"))
db.row_factory = sqlite3.Row
db.executescript("""
CREATE TABLE IF NOT EXISTS movies(id INTEGER PRIMARY KEY, title TEXT, category TEXT, year TEXT,
 description TEXT, poster TEXT, video TEXT, published INT DEFAULT 1, featured INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, joined INT);
CREATE TABLE IF NOT EXISTS favorites(uid INT, mid INT, PRIMARY KEY(uid, mid));
""")

def auth(req):
    """Telegram initData সার্ভারে যাচাই"""
    data = dict(parse_qsl(req.headers.get("X-Init-Data", "")))
    given = data.pop("hash", "")
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    good = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not TOKEN or not hmac.compare_digest(good.encode(), given.encode()) \
            or time.time() - int(data.get("auth_date", 0)) > 86400:
        raise web.HTTPUnauthorized()
    u = json.loads(data["user"])
    with db:
        db.execute("INSERT OR IGNORE INTO users VALUES(?,?,?)", (u["id"], u.get("first_name", ""), int(time.time())))
    return u

async def listing(req):
    u = auth(req)
    admin = u["id"] == ADMIN_ID
    rows = db.execute("SELECT m.*, f.uid IS NOT NULL AS fav FROM movies m LEFT JOIN favorites f "
                      "ON f.mid=m.id AND f.uid=? WHERE published=1 OR ? ORDER BY featured DESC, id DESC",
                      (u["id"], admin))
    stats = {t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("users", "movies")}
    return web.json_response({"movies": [dict(r) for r in rows], "admin": admin,
                              "stats": stats if admin else None, "user": u})

async def favorite(req):
    u, mid = auth(req), int(req.match_info["id"])
    with db:
        if not db.execute("DELETE FROM favorites WHERE uid=? AND mid=?", (u["id"], mid)).rowcount:
            db.execute("INSERT INTO favorites VALUES(?,?)", (u["id"], mid))
    return web.json_response({})

async def admin_api(req):
    if auth(req)["id"] != ADMIN_ID:
        raise web.HTTPForbidden()
    b = await req.json()
    action, mid = b.get("action"), b.get("id")
    with db:
        if action == "save":
            v = [str(b.get(k, "")).strip() for k in FIELDS]
            if not v[0] or any(x and not x.startswith("https://") for x in v[4:]):
                raise web.HTTPBadRequest()
            if mid:
                db.execute(f"UPDATE movies SET {','.join(k+'=?' for k in FIELDS)} WHERE id=?", v + [mid])
            else:
                db.execute(f"INSERT INTO movies({','.join(FIELDS)}) VALUES(?,?,?,?,?,?)", v)
        elif action == "delete":
            db.execute("DELETE FROM movies WHERE id=?", (mid,))
            db.execute("DELETE FROM favorites WHERE mid=?", (mid,))
        elif action == "publish":
            db.execute("UPDATE movies SET published=1-published WHERE id=?", (mid,))
        elif action == "feature":
            db.execute("UPDATE movies SET featured=(id=?)", (mid,))
    return web.json_response({})

PAGE = r"""<!doctype html><html lang="bn"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<script src="https://telegram.org/js/telegram-web-app.js"></script><title>CINEVERSE</title>
<style>
body{margin:0;padding:14px 14px 90px;background:#050814;color:#fff;font-family:system-ui}
h1,h2{color:#e8b84a}input,textarea,select{box-sizing:border-box;width:100%;margin:4px 0;padding:11px;border-radius:10px;border:1px solid #2a3560;background:#0c1633;color:#fff}
button{margin:3px;padding:9px 14px;border:0;border-radius:20px;background:#17234a;color:#fff}.on{background:#e8b84a;color:#000}
#grid{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}.card{background:#0c1633;border-radius:14px;overflow:hidden;padding-bottom:6px}
img{width:100%;aspect-ratio:2/3;object-fit:cover}video{width:100%}small{color:#aab3cc}
nav{position:fixed;bottom:0;left:0;right:0;display:flex;justify-content:center;background:#0c1633;padding:10px}
</style><h1>🎬 CINEVERSE</h1><div id="app">লোড হচ্ছে...</div><nav id="nav"></nav>
<script>
const tg=Telegram.WebApp;tg.ready();tg.expand();
let D,tab=location.hash=='#admin'?'admin':'home',cat='সব',q='';
const app=document.getElementById('app'),nav=document.getElementById('nav');
function el(t,text,click,cls){const e=document.createElement(t);if(text)e.textContent=text;if(click)e.onclick=click;if(cls)e.className=cls;return e}
async function api(url,body){const r=await fetch(url,{method:body?'POST':'GET',headers:{'X-Init-Data':tg.initData,'Content-Type':'application/json'},body:body&&JSON.stringify(body)});
 if(!r.ok){tg.showAlert('ব্যর্থ হয়েছে ('+r.status+')');throw r.status}return r.json()}
async function load(){try{D=await api('/api/movies');render()}catch(e){app.textContent='Telegram বট থেকে অ্যাপটি খুলুন।'}}
function card(m){const c=el('div','',null,'card');if(m.poster){const i=el('img');i.src=m.poster;i.onclick=()=>detail(m);c.append(i)}
 c.append(el('button',m.title,()=>detail(m)),el('br'),el('small',' '+m.category+' '+m.year));return c}
function detail(m){app.replaceChildren(el('button','← ফিরে যান',render),el('h2',m.title),el('small',m.category+' '+m.year),el('p',m.description));
 if(m.video){const v=el('video');v.controls=true;v.playsInline=true;v.src=m.video;const k='pos'+m.id;
  v.onloadedmetadata=()=>v.currentTime=+localStorage.getItem(k)||0;v.ontimeupdate=()=>localStorage.setItem(k,v.currentTime);app.append(v)}
 app.append(el('button',m.fav?'💔 ফেভারিট থেকে সরান':'❤️ ফেভারিটে রাখুন',async()=>{await api('/api/fav/'+m.id,{});m.fav=!m.fav;detail(m)}))}
function grid(){const g=document.getElementById('grid');const l=D.movies.filter(m=>m.published&&(tab!='fav'||m.fav)&&(cat=='সব'||m.category==cat)&&m.title.toLowerCase().includes(q.toLowerCase()));
 g.replaceChildren(...l.map(card));if(!l.length)g.append(el('p','কোনো মুভি নেই।'))}
function render(){nav.replaceChildren();const tabs=[['home','🏠 হোম'],['fav','❤️ ফেভারিট'],['me','👤 প্রোফাইল']];if(D.admin)tabs.push(['admin','🛠 অ্যাডমিন']);
 tabs.forEach(([k,n])=>nav.append(el('button',n,()=>{tab=k;render()},tab==k?'on':'')));app.replaceChildren();
 if(tab=='me'){app.append(el('h2',D.user.first_name),el('p','Telegram ID: '+D.user.id));return}
 if(tab=='admin'&&D.admin)return admin();
 const s=el('input');s.placeholder='🔍 মুভি খুঁজুন';s.value=q;s.oninput=()=>{q=s.value;grid()};app.append(s);
 ['সব',...new Set(D.movies.map(m=>m.category).filter(Boolean))].forEach(c=>app.append(el('button',c,()=>{cat=c;render()},cat==c?'on':'')));
 const g=el('div');g.id='grid';app.append(g);grid()}
async function act(action,id){await api('/api/admin',{action,id});load()}
function admin(m={}){app.replaceChildren(el('h2','অ্যাডমিন প্যানেল'),el('p','ইউজার: '+D.stats.users+' | মুভি: '+D.stats.movies));
 const f={},names={title:'নাম',category:'ক্যাটাগরি',year:'সাল',description:'বিবরণ',poster:'পোস্টার URL (https)',video:'ভিডিও URL (https mp4)'};
 for(const k in names){f[k]=el(k=='description'?'textarea':'input');f[k].placeholder=names[k];f[k].value=m[k]||'';app.append(f[k])}
 app.append(el('button',m.id?'আপডেট করুন':'মুভি যোগ করুন',async()=>{const b={action:'save',id:m.id};for(const k in f)b[k]=f[k].value;await api('/api/admin',b);load()},'on'));
 D.movies.forEach(x=>{const d=el('div','',null,'card');d.append(el('p',(x.featured?'⭐ ':'')+x.title),el('button','এডিট',()=>{admin(x);scrollTo(0,0)}),
  el('button',x.published?'লুকান':'প্রকাশ করুন',()=>act('publish',x.id)),el('button','ফিচার',()=>act('feature',x.id)),
  el('button','ডিলিট',()=>tg.showConfirm('ডিলিট করবেন?',ok=>ok&&act('delete',x.id))));app.append(d)})}
load();
</script></html>"""

async def index(_):
    return web.Response(text=PAGE, content_type="text/html")

async def call(s, method, **data):
    async with s.post(f"https://api.telegram.org/bot{TOKEN}/{method}", json=data) as r:
        res = await r.json()
    if not res.get("ok"):
        print("Telegram error:", method, res.get("description"))
    return res

async def bot():
    offset = 0
    async with ClientSession(timeout=ClientTimeout(total=40)) as s:
        while True:
            try:
                res = await call(s, "getUpdates", offset=offset, timeout=30)
                if not res.get("ok"):
                    await asyncio.sleep(5)
                for up in res.get("result", []):
                    offset = up["update_id"] + 1
                    msg = up.get("message", {})
                    words = msg.get("text", "").split()
                    if not words or msg["chat"]["type"] != "private":
                        continue
                    if words[0] == "/admin":
                        if msg["from"]["id"] != ADMIN_ID:
                            await call(s, "sendMessage", chat_id=msg["chat"]["id"], text="⛔ অনুমতি নেই।")
                            continue
                        text, label, url = "🛠 অ্যাডমিন প্যানেল", "প্যানেল খুলুন", BASE_URL + "/#admin"
                    else:
                        text, label, url = "🎬 CINEVERSE-এ স্বাগতম!", "অ্যাপ খুলুন", BASE_URL + "/"
                    await call(s, "sendMessage", chat_id=msg["chat"]["id"], text=text,
                               reply_markup={"inline_keyboard": [[{"text": label, "web_app": {"url": url}}]]})
            except Exception as e:
                print("Bot error:", type(e).__name__)
                await asyncio.sleep(5)

async def background(_):
    task = asyncio.create_task(bot())
    yield
    task.cancel()

def make_app():
    app = web.Application()
    app.add_routes([web.get("/", index), web.get("/api/movies", listing),
                    web.post(r"/api/fav/{id:\d+}", favorite), web.post("/api/admin", admin_api)])
    return app

if __name__ == "__main__":
    if not TOKEN or not BASE_URL.startswith("https://"):
        raise SystemExit("BOT_TOKEN এবং https BASE_URL সেট করুন।")
    app = make_app()
    app.cleanup_ctx.append(background)
    web.run_app(app, port=int(os.getenv("PORT", "8080")))
