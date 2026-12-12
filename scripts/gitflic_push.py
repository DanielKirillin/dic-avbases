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
LIMIT = 90 * 1024 * 1024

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
for i, b in enumerate(batches, 1):
    for k in range(0, len(b), 200):
        git("add", "--", *b[k:k + 200])
    git("commit", "-qm", f"зеркало баз, часть {i}/{len(batches)}")
print(f"файлов {len(files)}, коммитов {len(batches)}, {sum(s for _, s in files) / 1e6:.0f} МБ")
# лимит GitFlic — 100 МБ на одну отправку (pack), поэтому коммиты уходят по одному.
# 12.12: раньше первый коммит сразу заменял master (-f), и git не знал, что уже лежит на GitFlic, — каждый запуск заново слал все
# ~1,2 ГБ, а старые копии GitFlic не удаляет: за 4 дня репозиторий упёрся в 4 ГБ, master остался недозалитым (часть 14/15, 404 на базы).
# Теперь: (1) забираем вершину нынешнего master (--depth=1) — неизменившиеся файлы git больше не шлёт, уходят только новые;
# (2) коммиты копятся в отдельной ветке sync-tmp; (3) master переключается на готовую вершину одним шагом в самом конце —
# сбой посередине больше не оставляет зеркало наполовину пустым; (4) sync-tmp удаляется.
# 12.12 (второй прогон): полная вершина — 1,2 ГБ, GitFlic отдаёт ~0,3 МБ/с, fetch не уложился в 30 мин. Берём только коммит и деревья
# (--filter=blob:none, килобайты): git по ним знает, какие файлы уже лежат на GitFlic, и не шлёт их. Содержимое для этого не нужно.
try:
    lr = subprocess.run(["git", "ls-remote", REPO, "refs/heads/master"], capture_output=True, text=True, timeout=300)
except Exception as e:
    lr = None; print("GitFlic не ответил:", e, flush=True)
if lr is None or lr.returncode != 0:
    # 12.12: ssh к gitflic.ru таймаутил, пустой ответ принимался за «master нет» → «шлём всё». Нет ответа — не значит пусто: пропуск.
    print("GitFlic недоступен — этот запуск пропускаем, зеркало остаётся прежним", (lr.stderr.strip()[-200:] if lr else ""), flush=True)
    sys.exit(1)
has_master = bool(lr.stdout.strip())
if has_master:
    try:
        subprocess.run(["git", "-C", SRC, "fetch", "-q", "--depth=1", "--filter=blob:none", REPO, "master"], check=True, timeout=900)
        print("с GitFlic взят список нынешних файлов — отправятся только изменившиеся", flush=True)
    except Exception as e:
        # Слать всё заново нельзя: GitFlic старое не удаляет, три таких запуска — и снова 4 ГБ. master не тронут — зеркало целое, но вчерашнее.
        print("список файлов с GitFlic взять не удалось — этот запуск пропускаем, зеркало остаётся прежним:", e, flush=True)
        sys.exit(1)
else:
    print("на GitFlic ещё нет master — первая заливка, шлём всё", flush=True)
shas = subprocess.run(["git", "-C", SRC, "rev-list", "--reverse", "master"], check=True, capture_output=True, text=True).stdout.split()
TMP = "refs/heads/sync-tmp"
for i, sha in enumerate(shas):
    # --no-thin: не сжимать новое относительно файлов, которые есть только на GitFlic. Их содержимого у нас нет (blob:none), а GitFlic
    # отдельные объекты не отдаёт («unadvertised object … promisor remote», 12.12) — без этого push падал на изменившихся списках.
    git("push", "--no-thin", "-f", REPO, f"{sha}:{TMP}")
    print(f"отправлено {i + 1}/{len(shas)}", flush=True)
git("push", "-f", REPO, f"{shas[-1]}:refs/heads/master")
git("push", REPO, f":{TMP}")
print("master на GitFlic переключён на новую вершину", flush=True)
