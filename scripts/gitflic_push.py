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
import hashlib, json, os, subprocess, sys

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


pcapp = os.path.join(SRC, "pc-app")
if os.path.isdir(pcapp):
    dup = os.path.join(pcapp, "DICAntivirus_Setup.exe")
    if os.path.exists(dup): os.remove(dup)          # тот же файл, что и версия — второй раз не кладём
    for n in os.listdir(pcapp):
        f = os.path.join(pcapp, n)
        if n.startswith("DICAntivirus_Setup_") and n.endswith(".exe") and os.path.getsize(f) > LIMIT:
            split_installer(f, "pc-app/" + n)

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

batches, cur, size = [], [], 0
for p, s in files:
    if cur and size + s > LIMIT:
        batches.append(cur); cur, size = [], 0
    cur.append(p); size += s
if cur:
    batches.append(cur)

git("init", "-q", "-b", "master")
git("config", "user.name", "DIC mirror"); git("config", "user.email", "mirror@dicplay.local")
git("config", "core.autocrlf", "false")

# 12.12 — почему раньше каждый запуск слал все ~1,2 ГБ: история создавалась с нуля (без связи с тем, что уже на GitFlic), а git пропускает
# только то, что достижимо от предка новых коммитов. Проверено на самом GitFlic: коммит с тем же деревом, но без родителя — 132 объекта;
# тот же коммит с родителем = вершина GitFlic — 1 объект, 160 байт. GitFlic старое не удаляет → 4 ГБ за 4 дня.
# Теперь: (1) с GitFlic берём вершину master без содержимого файлов (--filter=blob:none, килобайты; полная — 1,2 ГБ при ~0,3 МБ/с);
# (2) новые коммиты продолжают эту историю → уходят только изменившиеся файлы; (3) коммиты копятся в ветке sync-tmp, master
# переключается одним шагом в конце (сбой посередине не оставляет зеркало пустым); (4) GitFlic не ответил — запуск пропускаем,
# всё заново не шлём. Дерево каждого коммита собирается с пустого индекса, так что исчезнувшие файлы (старые части) с GitFlic уходят.
try:
    lr = subprocess.run(["git", "ls-remote", REPO, "refs/heads/master"], capture_output=True, text=True, timeout=300)
except Exception as e:
    lr = None; print("GitFlic не ответил:", e, flush=True)
if lr is None or lr.returncode != 0:
    print("GitFlic недоступен — этот запуск пропускаем, зеркало остаётся прежним", (lr.stderr.strip()[-200:] if lr else ""), flush=True)
    sys.exit(1)
base = None
if lr.stdout.strip():
    try:
        subprocess.run(["git", "-C", SRC, "fetch", "-q", "--depth=1", "--filter=blob:none", REPO, "master"], check=True, timeout=900)
        base = subprocess.run(["git", "-C", SRC, "rev-parse", "FETCH_HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        git("update-ref", "refs/heads/master", base)        # новые коммиты — потомки вершины GitFlic; индекс остаётся пустым
        print("с GitFlic взята вершина master — отправятся только изменившиеся файлы", flush=True)
    except Exception as e:
        print("вершину master с GitFlic взять не удалось — этот запуск пропускаем, зеркало остаётся прежним:", e, flush=True)
        sys.exit(1)
else:
    print("на GitFlic ещё нет master — первая заливка, шлём всё", flush=True)

# Каждый коммит — ПОЛНЫЙ набор: дерево вершины GitFlic + уже залитые части с изменениями. git сравнивает новый коммит только с прямым
# родителем; если в родителе нет файлов следующих частей, он шлёт их заново (12.12: изменился 1 файл из 116, а ушло ~0,8 ГБ).
# Содержимого старых файлов у нас нет (blob:none) — поэтому read-tree / write-tree --missing-ok и commit-tree вручную.
if base:
    git("read-tree", base)
keep = {p for p, _ in files}
parent = base
for i, b in enumerate(batches, 1):
    for k in range(0, len(b), 200):
        git("add", "--", *b[k:k + 200])
    if i == len(batches):   # в последней части — убрать то, чего в новом наборе нет (старые части установщика и т.п.)
        gone = [p for p in subprocess.run(["git", "-C", SRC, "ls-files"], check=True, capture_output=True, text=True).stdout.splitlines() if p not in keep]
        for k in range(0, len(gone), 200):
            git("rm", "-q", "--cached", "--", *gone[k:k + 200])
        if gone: print("убрано с GitFlic:", len(gone), "файлов", flush=True)
    tree = subprocess.run(["git", "-C", SRC, "write-tree", "--missing-ok"], check=True, capture_output=True, text=True).stdout.strip()
    parent = subprocess.run(["git", "-C", SRC, "commit-tree", tree, *(["-p", parent] if parent else []), "-m", f"зеркало баз, часть {i}/{len(batches)}"],
                            check=True, capture_output=True, text=True).stdout.strip()
git("update-ref", "refs/heads/master", parent)
print(f"файлов {len(files)}, коммитов {len(batches)}, {sum(s for _, s in files) / 1e6:.0f} МБ", flush=True)

shas = subprocess.run(["git", "-C", SRC, "rev-list", "--reverse", "master", *(["--not", base] if base else [])],
                      check=True, capture_output=True, text=True).stdout.split()
TMP = "refs/heads/sync-tmp"
for i, sha in enumerate(shas):
    # --no-thin: не сжимать относительно файлов, которые есть только на GitFlic (их содержимого у нас нет, а отдельные объекты
    # GitFlic не отдаёт — «unadvertised object … promisor remote»).
    git("push", "--no-thin", "-f", REPO, f"{sha}:{TMP}")
    print(f"отправлено {i + 1}/{len(shas)}", flush=True)
git("push", "-f", REPO, f"{shas[-1]}:refs/heads/master")
git("push", REPO, f":{TMP}")
print("master на GitFlic переключён на новую вершину", flush=True)
