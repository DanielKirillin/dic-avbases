# -*- coding: utf-8 -*-
"""Заливка зеркала баз в GitFlic (решение Даниила 08.12: порядок GitFlic -> Яндекс -> GitHub).

Ветка master без истории: каждый раз новая, force-push, чтобы ежедневные фильтры не раздували репозиторий (лимит 4 ГБ).
Лимит GitFlic — 100 МБ на одну отправку, поэтому файлы раскладываются по коммитам до 90 МБ и отправляются по одному.
Установщики ПК (*.exe) сюда не идут: 600 МБ, остаются на GitHub/Яндексе.
Файлы доступны по https://gitflic.ru/project/daniilkirillin/dic-avbases/blob/raw?file=<путь>
"""
import os, subprocess, sys

SRC, REPO = sys.argv[1], sys.argv[2]
LIMIT = 90 * 1024 * 1024

def git(*a):
    subprocess.run(["git", "-C", SRC, *a], check=True)

files = []
for root, dirs, names in os.walk(SRC):
    dirs[:] = [d for d in dirs if d != ".git"]
    for n in names:
        full = os.path.join(root, n)
        p = os.path.relpath(full, SRC).replace("\\", "/")
        s = os.path.getsize(full)
        if p.endswith(".exe") or s > LIMIT:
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
# лимит GitFlic — 100 МБ на одну отправку (pack), поэтому коммиты уходят по одному: первый с -f, дальше дописываются
shas = subprocess.run(["git", "-C", SRC, "rev-list", "--reverse", "master"], check=True, capture_output=True, text=True).stdout.split()
for i, sha in enumerate(shas):
    git("push", *(["-f"] if i == 0 else []), REPO, f"{sha}:refs/heads/master")
    print(f"отправлено {i + 1}/{len(shas)}", flush=True)
