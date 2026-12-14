from .config import cfg

CSS = """
:root{--bg:#0c1410;--panel:#111c16;--line:#203026;--text:#e3ece6;--muted:#87a294;--green:#1db954;--green2:#17a247}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{background:var(--bg);color:var(--text);font:15px/1.65 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
nav{max-width:840px;margin:0 auto;padding:16px 20px;display:flex;gap:16px;align-items:baseline;border-bottom:1px solid var(--line);flex-wrap:wrap}
nav .brand{color:var(--green);font-weight:600}
nav a{color:var(--muted);text-decoration:none;font-size:14px}
nav a:hover{color:var(--green)}
main{max-width:840px;margin:0 auto;padding:36px 20px 80px}
h1{font-size:26px;margin:0 0 6px;letter-spacing:-.01em}
h2{font-size:18px;margin:34px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--line)}
h3{font-size:15px;margin:22px 0 6px;color:var(--green)}
p{margin:10px 0}
.muted{color:var(--muted)}
a{color:var(--green)}
code{background:var(--panel);border:1px solid var(--line);border-radius:4px;padding:1px 5px;font:13px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:#cfe9d9}
pre{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:12px 14px;overflow:auto;margin:12px 0}
pre code{background:none;border:0;padding:0;font-size:13px;line-height:1.55}
table{border-collapse:collapse;width:100%;margin:12px 0;font-size:14px}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.04em}
form{display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end;margin:18px 0;padding:14px;background:var(--panel);border:1px solid var(--line);border-radius:6px}
label{display:block;font-size:12px;color:var(--muted);margin-bottom:4px}
input,select{background:var(--bg);border:1px solid var(--line);border-radius:4px;color:var(--text);padding:8px 10px;font:inherit}
input:focus,select:focus{outline:none;border-color:var(--green)}
#query{flex:1 1 320px;min-width:200px}
#limit{width:90px}
button{background:var(--green);color:#06170d;border:1px solid var(--green);border-radius:4px;padding:9px 16px;font:inherit;font-weight:600;cursor:pointer}
button:hover{background:var(--green2);border-color:var(--green2)}
button:disabled{opacity:.5;cursor:progress}
.linkbtn{background:none;border:1px solid var(--line);color:var(--text);font-weight:400;padding:6px 10px;font-size:13px}
.linkbtn:hover{background:var(--panel);color:var(--green);border-color:var(--green)}
#status{margin:14px 0;font-size:14px;color:var(--muted);min-height:22px}
#status.error{color:#ff7676}
#status.ok{color:var(--green)}
.track{margin:0 0 30px}
.track h3{font-size:15px;color:var(--text);margin:0 0 2px}
.track .meta{color:var(--muted);font-size:13px;margin:0 0 10px}
.lyrics{margin:0;padding:0;list-style:none}
.lyrics li{margin:0 0 4px;white-space:pre-wrap}
.t{color:#5d7a6b;font:12px ui-monospace,Consolas,monospace;margin-right:10px}
.tools{margin-top:10px;display:flex;gap:8px;flex-wrap:wrap}
#toolbar{margin:0 0 14px;display:flex;gap:8px;flex-wrap:wrap}
footer{border-top:1px solid var(--line);margin-top:44px;padding-top:16px;color:var(--muted);font-size:13px}
hr{border:0;border-top:1px solid var(--line);margin:26px 0}
.legal{max-width:800px}
.legal h2{font-size:1.02rem;border:0;margin:30px 0 6px;padding:0;letter-spacing:0;color:var(--text)}
.legal p{color:var(--muted);margin:0 0 10px}
"""

NAV = (
    '<nav><span class="brand">Spotificated</span>'
    '<a href="/">Home</a><a href="/app">Lyrics</a><a href="/docs">Docs</a>'
    '<a href="/api/docs">API</a><a href="/legal">Legal</a></nav>'
)

HEAD = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width,initial-scale=1">'
    "<title>Spotificated</title><style>" + CSS + "</style></head><body>"
)

APP_JS = r"""
(function(){
"use strict";
var form=document.getElementById("form"),q=document.getElementById("query"),lim=document.getElementById("limit"),
fmt=document.getElementById("format"),st=document.getElementById("status"),res=document.getElementById("results"),
bar=document.getElementById("toolbar"),go=document.getElementById("go"),last=null;

function esc(v){return String(v==null?"":v).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;");}
function say(m,k){st.textContent=m||"";st.className=k||"";}
function t(ms){var n=Math.max(0,parseInt(ms||0,10)||0),m=Math.floor(n/60000),s=(n%60000)/1000;return String(m).padStart(2,"0")+":"+s.toFixed(2).padStart(5,"0");}
function lrc(l){return !l||!l.lines?"":l.lines.map(function(x){return "["+t(x.startTimeMs)+"] "+(x.words||"");}).join("\n");}
function txt(l){return !l||!l.lines?"":l.lines.map(function(x){return x.words||"";}).join("\n");}
function save(name,data){var b=new Blob([data],{type:"text/plain;charset=utf-8"}),u=URL.createObjectURL(b),a=document.createElement("a");a.href=u;a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(u);},1000);}

function block(x){
  var w=document.createElement("div");w.className="track";
  var artists=(x.artists||[]).join(", ");
  var h=document.createElement("h3");h.textContent=x.name||"unknown track";w.appendChild(h);
  var m=document.createElement("p");m.className="meta";m.textContent=artists+(x.album?" - "+x.album:"");w.appendChild(m);
  var l=x.lyrics;
  if(!l||!l.lines||!l.lines.length){
    var p=document.createElement("p");p.className="muted";p.textContent=x.error||"no lyrics available";w.appendChild(p);return w;
  }
  var ul=document.createElement("ul");ul.className="lyrics";
  var synced=l.syncType==="LINE_SYNCED";
  l.lines.forEach(function(line){
    var li=document.createElement("li");
    if(synced){var s=document.createElement("span");s.className="t";s.textContent=t(line.startTimeMs);li.appendChild(s);}
    li.appendChild(document.createTextNode(line.words||""));ul.appendChild(li);
  });
  w.appendChild(ul);
  var tools=document.createElement("div");tools.className="tools";
  var b1=document.createElement("button");b1.type="button";b1.className="linkbtn";b1.textContent="copy text";
  b1.onclick=function(){navigator.clipboard.writeText(txt(l)).then(function(){b1.textContent="copied";setTimeout(function(){b1.textContent="copy text";},1200);});};
  tools.appendChild(b1);
  var b2=document.createElement("button");b2.type="button";b2.className="linkbtn";b2.textContent="download .lrc";
  b2.onclick=function(){var base=((artists?artists+" - ":"")+(x.name||"track")).replace(/[\\/:*?"<>|]/g,"_");save(base+".lrc",lrc(l));};
  tools.appendChild(b2);
  w.appendChild(tools);
  return w;
}

function render(d){
  res.textContent="";bar.textContent="";
  if(d.candidates&&d.candidates.length>1){
    var row=document.createElement("p");
    row.appendChild(document.createTextNode("Other matches: "));
    d.candidates.forEach(function(c,i){
      if(i){row.appendChild(document.createTextNode(" | "));}
      var a=document.createElement("a");a.href="#";a.textContent=(c.artists||[]).join(", ")+" - "+c.name;
      a.onclick=function(e){e.preventDefault();run(c.url||c.id);};row.appendChild(a);
    });
    res.appendChild(row);
  }
  d.tracks.forEach(function(x){res.appendChild(block(x));});
  if(last&&d.lyricsAvailable>0){
    var z=document.createElement("button");z.type="button";z.className="linkbtn";
    z.textContent=d.count>1?"download all "+d.lyricsAvailable+" as .zip":"download .zip";
    z.onclick=function(){zip(z);};bar.appendChild(z);
  }
}

function zip(btn){
  if(!last)return;var old=btn.textContent;btn.disabled=true;btn.textContent="building...";
  fetch("/api/download",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(last)})
   .then(function(r){if(!r.ok)return r.json().then(function(b){throw new Error(b.detail||"download failed");});return r.blob();})
   .then(function(b){var u=URL.createObjectURL(b),a=document.createElement("a");a.href=u;a.download="spotificated-lyrics.zip";document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(u);},1000);})
   .catch(function(e){say(e.message,"error");})
   .then(function(){btn.disabled=false;btn.textContent=old;});
}

function run(raw){
  var v=(raw||q.value||"").trim();if(!v)return;
  q.value=v;
  last={query:v,limit:Math.max(1,Math.min(100,parseInt(lim.value,10)||20)),format:"json",include_lyrics:true};
  go.disabled=true;say("working...");res.textContent="";bar.textContent="";
  fetch("/api/scrape",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(last)})
   .then(function(r){return r.json().then(function(b){return {ok:r.ok,status:r.status,body:b};});})
   .then(function(o){
     if(!o.ok)throw new Error(o.body.detail||o.body.error||("failed ("+o.status+")"));
     render(o.body);
     say("found "+(o.body.count===1?"1 track":o.body.count+" tracks")+", lyrics for "+o.body.lyricsAvailable+".","ok");
   })
   .catch(function(e){say(e.message,"error");})
   .then(function(){go.disabled=false;});
}

form.addEventListener("submit",function(e){e.preventDefault();run(q.value);});
Array.prototype.forEach.call(document.querySelectorAll("[data-q]"),function(c){
  c.addEventListener("click",function(e){e.preventDefault();run(c.getAttribute("data-q"));});
});
fetch("/api/health").then(function(r){return r.json();}).then(function(i){
  if(!i.cookieConfigured){say("no SP_DC cookie on the server, lyrics need one, catalog still works.","error");}
}).catch(function(){});
})();
"""

APP_HTML = (
    HEAD
    + NAV
    + """
<main>
<h1>Spotificated</h1>
<p class="muted">Paste a track, album or playlist link, or type a search term.</p>
<form id="form">
  <div style="flex:1 1 320px;min-width:200px"><label for="query">Query</label>
  <input id="query" placeholder="https://open.spotify.com/track/... or bohemian rhapsody" autocomplete="off" spellcheck="false" style="width:100%"></div>
  <div><label for="limit">Tracks</label><input id="limit" type="number" min="1" max="100" value="20"></div>
  <div><label for="format">Extras</label>
    <select id="format"><option value="json">timed</option><option value="lrc">lrc</option><option value="text">plain</option></select>
  </div>
  <button id="go" type="submit">get lyrics</button>
</form>
<p class="muted">Examples:
<a href="#" data-q="https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC">track</a>,
<a href="#" data-q="https://open.spotify.com/album/1TkbyIkf6GSrO5e7gWS4AM">album</a>,
<a href="#" data-q="https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M">playlist</a>,
<a href="#" data-q="bohemian rhapsody">search</a>.
</p>
<div id="status"></div>
<div id="toolbar"></div>
<section id="results"></section>
<footer>Licensed under TLTSGM. Lyrics belong to their rights holders. See <a href="/legal">legal</a>.</footer>
</main>
<script>"""
    + APP_JS
    + "</script></body></html>"
)

DOCS_HTML = (
    HEAD
    + NAV
    + """
<main>
<h1>Documentation</h1>
<p>Spotificated scrapes the lyrics Spotify serves in its web player. Give it a track,
album or playlist link, a track id, or a search term, and it returns the lyrics,
line synced where Spotify has them.</p>

<h2>Base URL</h2>
<pre><code>http://127.0.0.1:8000</code></pre>
<p>Every endpoint lives under <code>/api</code>. The API is CORS enabled
(<code>Access-Control-Allow-Origin: *</code>), so browser JavaScript can call it directly.</p>

<h2>Quickstart</h2>
<pre><code>curl -s http://127.0.0.1:8000/api/search?q=bohemian+rhapsody</code></pre>
<p>Then pull the lyrics for whatever id comes back:</p>
<pre><code>curl -s http://127.0.0.1:8000/api/lyrics/2JiDi0qAXsPwhPqA2qaKGt</code></pre>

<h2>Authentication</h2>
<p>Two credential kinds exist and the server picks one for catalog lookups based on what you
configured in <code>.env</code>.</p>
<table>
<tr><th>configured</th><th>behavior</th></tr>
<tr><td>only <code>SP_DC</code></td><td>cookies. Catalog goes through the web player's GraphQL API.</td></tr>
<tr><td>only <code>SPOTIFY_CLIENT_ID</code> and <code>SPOTIFY_CLIENT_SECRET</code></td><td>app. Catalog goes through the official Web API.</td></tr>
<tr><td>both, <code>AUTH_PRIORITY=cookies</code></td><td>cookies win.</td></tr>
<tr><td>both, <code>AUTH_PRIORITY=app</code></td><td>app wins. This is the default.</td></tr>
<tr><td>neither</td><td>catalog lookups fail with <code>no_credentials</code>. Lyrics always need a cookie.</td></tr>
</table>
<p>Current mode: <code>__MODE__</code>. Cookie configured: <code>__COOKIE__</code>.
App configured: <code>__APP__</code>.</p>
<p>Lyrics always require <code>SP_DC</code>, because only the web player token is accepted by the
lyrics endpoint. You can also send <code>X-Sp-Dc</code> per request instead of the server setting one.</p>

<h2>Rate limiting</h2>
<p>Requests are counted per client IP over a fixed window. Every <code>/api</code> response carries
<code>X-RateLimit-Limit</code> and <code>X-RateLimit-Remaining</code>. Over the limit you get
<code>429</code> with a <code>Retry-After</code> header in seconds.</p>
<table>
<tr><th>setting</th><th>default</th></tr>
<tr><td><code>RATE_LIMIT</code></td><td>__LIMIT__ requests per window, 0 disables</td></tr>
<tr><td><code>RATE_LIMIT_WINDOW</code></td><td>__WINDOW__ seconds</td></tr>
</table>
<p class="muted">Note: the counter lives in process memory, so each serverless instance counts on
its own.</p>

<h2>Endpoints</h2>

<h3>GET /api/health</h3>
<p>Readiness and a summary of what is configured.</p>
<pre><code>curl -s http://127.0.0.1:8000/api/health</code></pre>

<h3>GET /api/search?q=&amp;limit=</h3>
<p>Track candidates. No lyrics, so it is cheap. Handy for a picker.</p>
<pre><code>curl -s "http://127.0.0.1:8000/api/search?q=queen&amp;limit=5"</code></pre>

<h3>POST /api/scrape</h3>
<p>The main one. Accepts a link, a URI, a bare id, or search text.</p>
<pre><code>curl -s -X POST http://127.0.0.1:8000/api/scrape \\
  -H "Content-Type: application/json" \\
  -d '{"query":"bohemian rhapsody","limit":20,"format":"json"}'</code></pre>
<table>
<tr><th>field</th><th>notes</th></tr>
<tr><td><code>query</code></td><td>required. link, uri, id or search text.</td></tr>
<tr><td><code>limit</code></td><td>max tracks for albums and playlists. default __DEF__, cap __MAX__.</td></tr>
<tr><td><code>format</code></td><td><code>json</code>, <code>lrc</code>, or <code>text</code>. Adds that representation per track.</td></tr>
<tr><td><code>include_lyrics</code></td><td>set false for metadata only.</td></tr>
</table>

<h3>POST /api/download</h3>
<p>Same body as scrape, returns a zip of <code>.lrc</code> files.</p>
<pre><code>curl -s -X POST http://127.0.0.1:8000/api/download \\
  -H "Content-Type: application/json" \\
  -d '{"query":"https://open.spotify.com/album/1TkbyIkf6GSrO5e7gWS4AM"}' -o lyrics.zip</code></pre>

<h3>GET /api/track/{id}</h3>
<p>One track plus its lyrics.</p>

<h3>GET /api/lyrics/{id}?format=</h3>
<p>Just the lyrics. <code>json</code>, <code>lrc</code> or <code>text</code>.</p>
<pre><code>curl -s "http://127.0.0.1:8000/api/lyrics/2JiDi0qAXsPwhPqA2qaKGt?format=lrc"</code></pre>

<h3>GET /api/collection/{kind}/{id}?limit=</h3>
<p><code>kind</code> is <code>album</code> or <code>playlist</code>.</p>

<h2>Errors</h2>
<p>Failures come back as JSON with an <code>error</code> slug and a human <code>detail</code>.</p>
<pre><code>{"error":"no_cookie","detail":"no sp_dc configured, set SP_DC or send an X-Sp-Dc header"}</code></pre>
<table>
<tr><th>slug</th><th>meaning</th></tr>
<tr><td><code>no_cookie</code></td><td>lyrics need a cookie and none is configured.</td></tr>
<tr><td><code>cookie_invalid</code></td><td>the cookie is dead, grab a fresh one.</td></tr>
<tr><td><code>rate_limited</code></td><td>either our limit or Spotify's.</td></tr>
<tr><td><code>not_found</code></td><td>no such item, or no lyrics for it.</td></tr>
<tr><td><code>no_credentials</code></td><td>nothing configured for catalog lookups.</td></tr>
</table>

<footer>Licensed under TLTSGM. Lyrics belong to their rights holders. Raw OpenAPI schema at
<a href="/api/openapi.json">/api/openapi.json</a>, browsable at <a href="/api/docs">/api/docs</a>.</footer>
</main>
</body></html>"""
)


def docs_html():
    mode = cfg.auth_mode or "none"
    return (
        DOCS_HTML.replace("__MODE__", mode)
        .replace("__COOKIE__", "yes" if cfg.has_cookie else "no")
        .replace("__APP__", "yes" if cfg.has_app else "no")
        .replace("__LIMIT__", str(cfg.rate_limit))
        .replace("__WINDOW__", str(cfg.rate_window))
        .replace("__DEF__", str(cfg.default_limit))
        .replace("__MAX__", str(cfg.max_limit))
    )


FALLBACK_HOME = (
    HEAD
    + NAV
    + """
<main>
<h1>Spotificated</h1>
<p>No home page folder found.</p>
<p class="muted">Create <code>mainpage/mainpage.html</code> (and any assets beside it) to replace this
page, or point <code>HOME_DIR</code> somewhere else. Files in that folder are served from the site root,
so a stylesheet next to it is just <code>/mainpage.css</code>.</p>
<p><a href="/app">Open the lyrics tool</a> or read the <a href="/docs">docs</a>.</p>
</main>
</body></html>"""
)


LEGAL_HTML = (
    HEAD
    + NAV
    + """
<main>
<div class="legal">
<h1>Legal Notice</h1>
<p class="muted">Disclaimer.</p>

<h2>1. Non-Affiliation</h2>
<p>Spotificated, its author, and any associated contributors (collectively, "the Project") are not affiliated with, endorsed by, sponsored by, or officially connected to Spotify AB or any of its subsidiaries or affiliates ("Spotify"). Spotify is a trademark of Spotify AB. All other trademarks belong to their respective owners.</p>

<h2>2. License</h2>
<p>The source code is released under The License That Spotificated Guy Made, version 1.1, abbreviated TLTSGM. That license is the operative grant. It lets you do anything you want with the code: run it, study it, share it, modify it, host it, or sell it, commercial use included. It carries exactly two conditions. Keep the copyright notice, under section 3(a). And if you modify the code, publish your modified source, under section 3(c), which section 6 extends to modified versions you let other people reach over a network. If any statement in this notice can be read as conflicting with that license, or as adding a restriction to it, the license governs. The full text ships in the <code>LICENSE</code> file at the repository root.</p>

<h2>3. Non-Commercial Conduct</h2>
<p>The Project itself generates no revenue. The author charges nothing, runs no advertising, and earns no money from it. That describes how the Project is funded and maintained. It is a statement about the author's own conduct, not a limitation on you. The license places no restriction on commercial use, so you are free to use the code commercially, and nothing here adds conditions to that.</p>

<h2>4. Content &amp; Rights</h2>
<p>All lyrics, metadata, and content parsed from Spotify or other platforms remain the property of their respective rights holders. The Project claims no ownership over such content and does not host or distribute it; it merely parses and displays it. The license above covers the source code only, not any content it retrieves.</p>

<h2>5. Author Jurisdiction</h2>
<p>The repository owner and author, itzdanti, is located in the Russian Federation. Nothing in this notice waives any rights, defenses, or objections available under applicable law, including those arising from the author's jurisdiction of residence.</p>

<h2>6. Contributors &amp; Forks</h2>
<p>Contributors, forks, and downstream users operate independently. No representation is made regarding their jurisdiction, and the author asserts no jurisdictional claims or defenses on their behalf.</p>

<h2>7. No Warranty</h2>
<p>Provided "as is", without warranty of any kind, express or implied. This restates section 8 of the license and adds nothing to it.</p>

<h2>8. Limitation of Liability</h2>
<p>The author and contributors are not liable for any claims, damages, or liabilities arising from the use of the Project. This restates section 9 of the license and adds nothing to it. Section 10 explains what happens if sections 8 and 9 cannot be given effect as written.</p>

<h2>9. Good Faith</h2>
<p>This Project is maintained in good faith as a non-commercial, open-source effort. Any rights holder with a concern is encouraged to make contact directly before pursuing formal action.</p>
</div>
</main>
</body></html>"""
)
