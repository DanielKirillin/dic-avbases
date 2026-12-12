# -*- coding: utf-8 -*-
"""Заливка зеркала баз в GitFlic (решение Даниила 08.12: порядок GitFlic -> Яндекс -> GitHub).

Ветка master без истории: каждый раз новая, force-push, чтобы ежедневные фильтры не раздували репозиторий (лимит 4 ГБ).
Лимит GitFlic — 100 МБ на одну отправку, поэтому файлы раскладываются по коммитам до 90 МБ и отправляются по одному.
Установщик ПК (600 МБ) режется на части по 85 МБ (11.12, Даниил: «везде GitFlic первым… реши, как это обойти»):
  pc-app/parts/<файл>.001, .002, … и pc-app/parts/<файл>.json — {file, size, sha256, parts: [{name, size, sha256}]}.
Собирают их загрузчик с сайта (DICAntivirus_Setup_Web.exe) и обновление программы; итог сверяется с подписанным
dic_pc_update.json. Дубликат pc-app/DICAntivirus_Setup.exe не кладём. Прочие файлы > 90 МБ (модуль Атома) — пропуск.
Файлы доступны по https://gitflic.ru/project/daniilkirillin/dic-avbases/blob/raw?file=<путь>
"""
import hashlib, json, os, subprocess, sys, time, urllib.request

SRC, REPO = sys.argv[1], sys.argv[2]
LIMIT = int(os.environ.get("GF_LIMIT_MB", "90")) * 1024 * 1024   # GF_LIMIT_MB — только для проверки на малых файлах

def git(*a):
    subprocess.run(["git", "-C", SRC, *a], check=True)

PART = 85 * 1024 * 1024


def split_installer(full, rel):
    """pc-app/X.exe -> pc-app/parts/X.exe.NNN + X.exe.json; исходный файл удаляется."""
    d = os.path.join(SRC, "pc-app", "parts"); os.makedirs(d, exist_ok=True)
    name = os.path.basename(full); whole = hashlib.sha256(); parts = []
    with open(full, "rb") as f:
        i = 0
        while True:
            chunk = f.read(PART)
            if not chunk: break
            i += 1; whole.update(chunk)
            pn = f"{name}.{i:03d}"
            with open(os.path.join(d, pn), "wb") as o: o.write(chunk)
            parts.append({"name": pn, "size": len(chunk), "sha256": hashlib.sha256(chunk).hexdigest()})
    size = os.path.getsize(full); os.remove(full)
    json.dump({"file": name, "size": size, "sha256": whole.hexdigest(), "parts": parts},
              open(os.path.join(d, name + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"установщик {rel}: {len(parts)} частей по {PART >> 20} МБ")


# 13.12 (Даниил: «Отдельный проект»): установщик ПК (600 МБ на выпуск) — в своём проекте GitFlic dic-pc-app, базы — в dic-avbases.
# GitFlic старое не удаляет: раньше каждый выпуск съедал 600 МБ общего лимита 4 ГБ; теперь установщики забивают только свой проект
# (~6 выпусков, потом пересоздать по письму счётчика), а базы для телефонов растут медленно.
#   GF_MODE=bases     — всё, кроме установщиков (описание pc-app/dic_pc_update.json остаётся здесь);
#   GF_MODE=installer — только pc-app/DICAntivirus_Setup_<версия>.exe, порезанный на части (pc-app/parts/…).
MODE = os.environ.get("GF_MODE", "bases")
pcapp = os.path.join(SRC, "pc-app")
if MODE == "installer":
    for root, dirs, names in os.walk(SRC, topdown=False):
        for n in names:
            f = os.path.join(root, n)
            if not (os.path.dirname(f) == pcapp and n.startswith("DICAntivirus_Setup_") and n.endswith(".exe")):
                os.remove(f)
        for d in dirs:
            dd = os.path.join(root, d)
            if d != ".git" and not os.listdir(dd): os.rmdir(dd)
    if os.path.isdir(pcapp):
        for n in os.listdir(pcapp):
            split_installer(os.path.join(pcapp, n), "pc-app/" + n)
elif os.path.isdir(pcapp):
    for n in os.listdir(pcapp):
        if n.startswith("DICAntivirus_Setup") and n.endswith(".exe"):
            os.remove(os.path.join(pcapp, n))            # установщики — в dic-pc-app; сайт и Яндекс берут их из out/, не отсюда

PROJ = REPO.rsplit(":", 1)[-1].removesuffix(".git")         # daniilkirillin/dic-avbases | daniilkirillin/dic-pc-app
RAW = os.environ.get("GF_RAW", f"https://gitflic.ru/project/{PROJ}/blob/raw?file=")   # GF_RAW — для проверки
STATE = ".mirror/state.json"                       # счётчик залитого объёма — лежит в самом зеркале
WARN = int(float(os.environ.get("GF_WARN_GB", "3.3")) * 1e9)   # лимит GitFlic 4 ГБ; предупреждаем заранее
FAILSAFE = "зеркало временно пустое: заливка не прошла"
STATUS = os.environ.get("GF_STATUS", "gf_status.txt")          # для шага «Проверить GitFlic» в mirror-sync


def out(*a):
    return subprocess.run(["git", "-C", SRC, *a], check=True, capture_output=True, text=True).stdout


def status(msg):
    msg = f"[{PROJ.split('/')[-1]}] {msg}"
    print(msg, flush=True)
    with open(STATUS, "a", encoding="utf-8") as f:
        f.write(msg + "\n")


files = []
for root, dirs, names in os.walk(SRC):
    dirs[:] = [d for d in dirs if d != ".git"]
    for n in names:
        full = os.path.join(root, n)
        p = os.path.relpath(full, SRC).replace("\\", "/")
        s = os.path.getsize(full)
        if s > LIMIT:
            print("не для GitFlic, пропускаю:", p, s // 1048576, "МБ")
            os.remove(full)
            continue
        files.append((p, s))
files.sort()

git("init", "-q", "-b", "master")
git("config", "user.name", "DIC mirror"); git("config", "user.email", "mirror@dicplay.local")
git("config", "core.autocrlf", "false")

# 12.12 — почему раньше каждый запуск слал все ~1,2 ГБ и за 4 дня забил 4 ГБ (GitFlic старое не удаляет): git пропускает только то, что есть
# в ПРЯМОМ родителе нового коммита. Поэтому: (1) с GitFlic берём вершину master без содержимого файлов (--filter=blob:none, килобайты);
# (2) каждый новый коммит — полный набор поверх неё (read-tree + write-tree --missing-ok + commit-tree) → уходят только изменившиеся файлы
# (проверено на GitFlic: повтор без изменений — 1,5 мин, объём не вырос); (3) коммиты копятся в ветке sync-tmp, master переключается
# одним шагом в конце; (4) GitFlic не ответил — запуск пропускаем, всё заново не шлём.
try:
    lr = subprocess.run(["git", "ls-remote", REPO, "refs/heads/master"], capture_output=True, text=True, timeout=300)
except Exception as e:
    lr = None; print("GitFlic не ответил:", e, flush=True)
if lr is None or lr.returncode != 0:
    status("GitFlic недоступен — запуск пропущен, зеркало осталось прежним " + (lr.stderr.strip()[-200:] if lr else ""))
    sys.exit(1)
base = None                                        # полный коммит, поверх которого строим (не «пустой» аварийный)
if lr.stdout.strip():
    try:
        subprocess.run(["git", "-C", SRC, "fetch", "-q", "--depth=2", "--filter=blob:none", REPO, "master"], check=True, timeout=900)
        base = out("rev-parse", "FETCH_HEAD").strip()
        if out("log", "-1", "--format=%s", base).strip() == FAILSAFE:
            # прошлый запуск оставил аварийный «пустой» коммит — строим поверх полного под ним, иначе git пошлёт всё заново
            parents = out("log", "-1", "--format=%P", base).split()
            base = parents[0] if parents else None
            print("на GitFlic аварийный пустой коммит — строим поверх прежнего полного", flush=True)
        print("с GitFlic взята вершина master — отправятся только изменившиеся файлы", flush=True)
    except Exception as e:
        status(f"вершину master с GitFlic взять не удалось — запуск пропущен, зеркало осталось прежним: {e}")
        sys.exit(1)
else:
    print("на GitFlic ещё нет master — первая заливка, шлём всё", flush=True)

# Счётчик объёма: сколько байт новых файлов уходит в этот раз (по отпечаткам git против дерева вершины). GitFlic хранит сжатое,
# так что счёт с запасом. Без прошлого счётчика (новый проект) за начало берём весь нынешний набор.
old_ids = set()
if base:
    for line in out("ls-tree", "-r", base).splitlines():
        old_ids.add(line.split()[2])
ids = subprocess.run(["git", "-C", SRC, "hash-object", "--stdin-paths"], input="\n".join(p for p, _ in files),
                     check=True, capture_output=True, text=True).stdout.split()
new_bytes = sum(sz for (p, sz), oid in zip(files, ids) if oid not in old_ids)
prev = None
if base:
    try:
        with urllib.request.urlopen(RAW + STATE + "&t=" + str(int(time.time())), timeout=60) as r:
            prev = int(json.loads(r.read().decode("utf-8"))["total_bytes"])
    except Exception:
        prev = None
# без прошлого счётчика за начало — то, что уже лежит на GitFlic (файлы с теми же отпечатками), иначе новое считалось бы дважды (13.12)
total = (prev if prev is not None else sum(sz for (p, sz), oid in zip(files, ids) if oid in old_ids)) + new_bytes
os.makedirs(os.path.join(SRC, ".mirror"), exist_ok=True)
json.dump({"total_bytes": total, "this_run_bytes": new_bytes, "warn_bytes": WARN, "limit_bytes": 4_000_000_000,
           "updated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())},
          open(os.path.join(SRC, STATE), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
files.append((STATE, os.path.getsize(os.path.join(SRC, STATE))))
print(f"новых данных в этот раз: {new_bytes / 1e6:.1f} МБ; всего залито в проект (оценка): {total / 1e9:.2f} ГБ из 4", flush=True)

batches, cur, size = [], [], 0
for p, s in files:
    if cur and size + s > LIMIT:
        batches.append(cur); cur, size = [], 0
    cur.append(p); size += s
if cur:
    batches.append(cur)

if base:
    git("read-tree", base)
keep = {p for p, _ in files}
parent = base
for i, b in enumerate(batches, 1):
    for k in range(0, len(b), 200):
        git("add", "--", *b[k:k + 200])
    if i == len(batches):   # в последней части — убрать то, чего в новом наборе нет (старые части установщика и т.п.)
        gone = [p for p in out("ls-files").splitlines() if p not in keep]
        for k in range(0, len(gone), 200):
            git("rm", "-q", "--cached", "--", *gone[k:k + 200])
        if gone: print("убрано с GitFlic:", len(gone), "файлов", flush=True)
    tree = out("write-tree", "--missing-ok").strip()
    parent = out("commit-tree", tree, *(["-p", parent] if parent else []), "-m", f"зеркало баз, часть {i}/{len(batches)}").strip()
git("update-ref", "refs/heads/master", parent)
print(f"файлов {len(files)}, коммитов {len(batches)}, {sum(s for _, s in files) / 1e6:.0f} МБ", flush=True)

shas = out("rev-list", "--reverse", "master", *(["--not", base] if base else [])).split()
TMP = "refs/heads/sync-tmp"
try:
    for i, sha in enumerate(shas):
        # --no-thin: не сжимать относительно файлов, которые есть только на GitFlic (их содержимого у нас нет, а отдельные объекты
        # GitFlic не отдаёт — «unadvertised object … promisor remote»).
        git("push", "--no-thin", "-f", REPO, f"{sha}:{TMP}")
        print(f"отправлено {i + 1}/{len(shas)}", flush=True)
    git("push", "-f", REPO, f"{shas[-1]}:refs/heads/master")
except Exception as e:
    # Защита от «застывших» баз (12.12: GitFlic был полон и часами раздавал утренние базы — программы берут первый ответивший
    # источник). Ставим на master крошечный коммит без баз (несколько КБ — пролезает и в полный репозиторий): программы получат
    # «нет файла» и сами пойдут на Яндекс/GitHub за свежим. Родитель — прежний полный коммит, чтобы следующая заливка не слала всё.
    status(f"заливка в GitFlic не прошла ({e}) — ставлю пустое зеркало, программы уйдут на Яндекс")
    try:
        blob = subprocess.run(["git", "-C", SRC, "hash-object", "-w", "--stdin"], check=True, capture_output=True,
                              input="Зеркало баз DIC временно обновляется. Программы берут файлы с Яндекса и GitHub.\n".encode("utf-8")).stdout.decode().strip()
        tree = subprocess.run(["git", "-C", SRC, "mktree"], input=f"100644 blob {blob}\tREADME.md\n".encode(), check=True,
                              capture_output=True).stdout.decode().strip()
        fs = out("commit-tree", tree, *(["-p", base] if base else []), "-m", FAILSAFE).strip()
        git("push", "--no-thin", "-f", REPO, f"{fs}:refs/heads/master")
        status("пустое зеркало поставлено")
    except Exception as e2:
        status(f"и пустое зеркало поставить не удалось: {e2}")
    sys.exit(1)
subprocess.run(["git", "-C", SRC, "push", "-q", REPO, f":{TMP}"])
print("master на GitFlic переключён на новую вершину", flush=True)
if total > WARN:
    status(f"GitFlic почти полон: залито ~{total / 1e9:.2f} ГБ из 4 (порог {WARN / 1e9:.1f}). Пора пересоздать проект (5 минут).")
