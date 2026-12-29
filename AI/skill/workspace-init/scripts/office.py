"""V1.1 project office setup. All actions are previews unless --apply is given."""
import argparse
from contextlib import contextmanager
from fnmatch import fnmatch
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote, unquote
import uuid

ASSETS = Path(__file__).resolve().parents[1] / "assets/templates"
RULES = "AGENTS.md"
DESK = "办公桌.md"
BOARD = ".office/项目看板.md"
TASK = "chore/setup-workspace"
LEGACY_TASK = "chore/workspace-b2"
OLD = "<!-- workspace-init V1.0 -->"
MARK = re.compile(r"(?:\A\ufeff|^)<!-- workspace-init (?:V1\.1|V1\.0 B2) id=([0-9a-f]{32}) -->\r?$", re.M)
SECTIONS = ("主管速览", "本轮目标", "工作计划", "当前决定", "工作交接")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(root, *args, allowed=(0,)):
    result = subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.quotePath=false", "-C", str(root), *args],
        capture_output=True, env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
    )
    if result.returncode not in allowed:
        raise ValueError((result.stderr or result.stdout).decode(errors="replace").strip()
                         or f"git {args[0]} 失败")
    return result


def git(root, *args):
    return run(root, *args).stdout.decode().rstrip("\n")


def exists(path):
    try:
        path.lstat()
        return True
    except (FileNotFoundError, NotADirectoryError):
        return False


def safe(path, *, directory=False):
    for p in (path, *path.parents):
        if exists(p):
            require(not p.is_symlink() and not p.is_junction(), f"路径含链接或联接点 {p}")
            if p != path or directory:
                require(p.is_dir(), f"需要目录，但已被占用 {p}")
            else:
                require(p.is_file() and p.stat().st_nlink == 1, f"需要独立普通文件 {p}")


def writable(path, apply):
    while not exists(path):
        path = path.parent
    if not os.access(path, os.W_OK):
        if apply:
            raise PermissionError(f"写入权限预检受限 {path}")
        print("写入权限预检可能受限，请核实", path)


def external(folder):
    safe(folder, directory=True)
    for p in (folder, *folder.parents):
        require(not exists(p / ".git") and not (
            (p / "HEAD").is_file() and (p / "objects").is_dir()),
            f"管理与备份必须在所有 Git 仓库之外，冲突位置 {p}")


def write_new(path, data):
    safe(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Publish a complete file without replacing a concurrently created destination.
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    stream = temp.open("xb")
    try:
        with stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        require(temp.read_bytes() == data, f"写入不完整，未发布 {path}")
        if os.name == "nt":
            temp.rename(path)  # Windows rename refuses an existing destination.
        else:
            os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    try:
        saved = path.read_bytes()
    except OSError as error:
        raise ValueError(f"保存结果未确认，无法回读 {path}。核实读取权限后复查原件，勿重复写入。{error}") from error
    require(saved == data, f"保存结果未确认，回读不一致，请核对 {path}")
    return saved


def template(name, values):
    text = (ASSETS / (name + ".tmpl")).read_text(encoding="utf-8")
    return re.sub(r"{{(\w+)}}", lambda m: values[m[1]], text)


def project_id(text):
    ids = MARK.findall(text)
    require(len(ids) <= 1 and len(re.findall(r"<!-- workspace-init (?!V1\.0 -->)", text)) == len(ids),
            "项目标识缺损或重复，先核实入口")
    return ids[0] if ids else None


def branches(repo):
    records = git(repo, "worktree", "list", "--porcelain", "-z").split("\0\0")
    result = {}
    for record in records:
        fields = dict(s.partition(" ")[::2] for s in record.split("\0"))
        if "worktree" in fields:
            result[Path(fields["worktree"])] = fields.get("branch", "")
    require(next(iter(result)) == repo, "请从 worktree list 首条给出的主工程根目录运行")
    return result


def blob(repo, ref, name):
    entry = git(repo, "ls-tree", ref, "--", name)
    if not entry:
        return None
    require(entry.startswith(("100644 ", "100755 ")), f"来源不是普通文件 {ref} {name}")
    return run(repo, "show", f"{ref}:{name}").stdout


def candidates(root):
    # Include the index, ignored files and untracked additions, without reading their text.
    return set(git(root, "ls-files", "--cached", "--others", "-z", "--",
                   ":(glob)**/项目看板.md").split("\0")) - {""}


def source(repo, base, refs, trees):
    """Locate sources before opening any legacy text. Never infer consent from a path."""
    office = "refs/heads/office"
    stations = [p for p, ref in trees.items() if ref == office]
    require(len(stations) <= 1 and (not stations or office in refs),
            "旧协调工位未完成或不唯一，请核对原现场")
    require(not any(ref.startswith("refs/remotes/") and ref.endswith("/office") for ref in refs)
            or office in refs, "发现远程旧分支，先核实旧资料与原设备")
    local = candidates(repo)
    committed = set(git(repo, "ls-tree", "-r", "-z", "--name-only", base).split("\0"))
    local.update(p for p in committed if Path(p).name == "项目看板.md")
    require(not local - {BOARD}, "存在其他候选看板（含暂存或未跟踪），请先确认唯一来源")
    require(not (local and office in refs), "存在工程和协调分支两份候选，保留双方并先核实")
    for p in trees:
        if p == repo:
            continue
        require(not {"主管办公室", "私人区域"}.intersection(p.parts),
                "登记工位位于受限区域，需先核对访问范围")
        safe(p, directory=True)
        require((p / ".git").is_file() and Path(git(p, "rev-parse", "--show-toplevel")) == p
                and git(p, "rev-parse", "--path-format=absolute", "--git-common-dir") ==
                git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"),
                f"工位丢失或归属异常，先核实 {p}")
        if p not in stations:
            require(not candidates(p), f"其他工位也有候选看板，先核对 {p}")
    if office in refs:
        legacy_files = git(repo, "ls-tree", "-r", "-z", "--name-only", office).split("\0")
        require(all(p == BOARD or Path(p).name != "项目看板.md" for p in legacy_files),
                "旧分支有多个候选看板")
        if not stations:
            print("旧分支无工位，只能核实已提交内容。请先查原设备的未提交工作")
            return office, None
        p = stations[0]
        require(git(p, "symbolic-ref", "HEAD") == office, "旧工位分支变化，请重新核实")
        require(not candidates(p) - {BOARD}, "旧工位有其他候选看板")
        return office, p
    if local:
        return base, repo
    return None


def snapshot(repo, origin):
    ref, where = origin
    data = {}
    committed = blob(repo, ref, BOARD)
    if committed is not None:
        data["提交"] = committed
    if where:
        path = where / BOARD
        safe(path)
        require(path.is_file(), "旧表缺失或已删除，先核实最近现场")
        require(not git(where, "ls-files", "-u", "--", BOARD), "先解决旧看板的合并冲突")
        if git(where, "ls-files", "--stage", "--", BOARD):
            data["暂存"] = run(where, "show", ":" + BOARD).stdout
        data["现场"] = path.read_bytes()
    require(data and list(data.values())[-1].strip(), "旧表缺失或为空，不能以空桌代替")
    return data


def slug(title):
    return re.sub(r"[^\w -]", "", title.strip().lower()).replace(" ", "-")


def check_anchor(text, anchor):
    headings = re.findall(r"(?m)^#{1,6}[ \t]+(.+)$", text)
    require(sum(slug(h) == unquote(anchor).lower() for h in headings) == 1,
            f"锚点 #{anchor} 不是唯一可核实的标题，请人工核对")


def relink(text, where, folder, old_title, digest):
    """Rebase local Markdown references. Leave complex formats to a reviewed migration."""
    require(not re.search(r"(?im)<(?:img|a)\s|!\[\[|^\s*\[[^]]+\]:|\]\(\s*<", text),
            "包含特殊附件或引用式链接，请先人工核对并迁移")
    pattern = re.compile(r"(\]\()([^()\r\n]+)(\))")
    require(text.count("](") == len(pattern.findall(text)), "复杂 Markdown 链接需人工核对")

    def replace(m):
        raw = m[2]
        if raw.startswith(("https://", "http://", "mailto:")):
            return m[0]
        name, sep, anchor = raw.partition("#")
        if not name or unquote(name) in ("项目看板.md", "./项目看板.md"):
            if old_title and unquote(anchor).lower() == slug(old_title):
                anchor = "主管速览"
            if anchor:
                check_anchor(text, anchor)
            return m[1] + (sep + anchor if anchor else quote(DESK)) + m[3]
        require(where is not None, "仅有旧分支，无法核对相对附件。先恢复原附件或人工迁移")
        path = Path(unquote(name))
        require(not path.anchor and ":" not in str(path) and "?" not in name,
                "绝对路径或特殊链接需人工核对")
        target = Path(os.path.abspath(where / ".office" / path))
        require(target.is_relative_to(where) and not
                {".git", "私人区域", "主管办公室"}.intersection(p.lower() for p in target.relative_to(where).parts),
                "引用指向来源工程以外，先确认附件归属")
        safe(target, directory=target.is_dir())
        require(target.exists(), f"附件或链接目标不存在 {target}")
        require(target != where / BOARD, "旧表自引用请改用页内锚点")
        new = Path(os.path.relpath(target, folder)).as_posix()
        require((folder / new).resolve() == target, "链接迁移校验失败")
        if anchor:
            require(target.suffix.lower() in (".md", ".markdown"), "特殊附件锚点需人工核对")
            check_anchor(target.read_text(encoding="utf-8-sig"), anchor)
        if target.is_file():
            with target.open("rb") as stream:
                fingerprint = hashlib.file_digest(stream, "sha256")
            digest.update(fingerprint.digest())
            print("核对附件与独立备份", new, fingerprint.hexdigest()[:12])
        else:
            print("仅核对目录存在，内容需人工核实", new)
        return m[1] + quote(new, safe="/.-_") + sep + anchor + m[3]

    return pattern.sub(replace, text)


def migrate(repo, origin, folder, values, *, verify_only=False):
    versions = snapshot(repo, origin)
    text = list(versions.values())[-1].decode("utf-8-sig").replace("\r\n", "\n")
    require(not project_id(text), "来源已有项目标识，先核对归属")
    require(text.strip(), "旧表无有效内容，先查原件")
    require(not re.search(r"(?m)^\s*(`{3,}|~{3,})", text), "含围栏代码，请人工核对标题和链接")
    header = template(DESK, values).split("\n\n", 1)[0]
    old_title = ""
    if text.splitlines()[0] in ("# 项目看板", f"# {repo.name} · 项目看板"):
        old_title = text.splitlines()[0][2:]
        text = text.partition("\n")[2].lstrip("\n")
    require(text.strip(), "旧表只有标题，先查原件")
    missing = [s for s in SECTIONS if "## " + s not in text.splitlines()]
    overview = re.search(r"(?ms)^## 主管速览$\n.*?(?=^#{1,2} |\Z)", text)
    if overview:
        body = overview[0].rstrip("\n") + "\n\n" + text[:overview.start()] + text[overview.end():]
    else:
        body = ("## 主管速览\n\n- 待拍板　待核实\n- 最近交付与证据　待核实\n"
                "- 当前重点　核对下方旧表与原件\n- 下一步　确认决定、进度和交接后再接续\n\n" + text)
    for heading in missing:
        if heading != "主管速览":
            body += f"\n\n## {heading}\n\n待核实，沿用上方迁移记录，不推定授权。\n"
    check_sections(body)
    digest = hashlib.sha256()
    body = relink(body, origin[1], folder, old_title, digest)
    content = (header + "\n\n" + body).encode()
    print("来源", origin[0], "按最后一项迁移，保留全部快照。待补核", missing)
    for label, data in versions.items():
        fingerprint = hashlib.sha256(data).hexdigest()
        print(label, len(data), fingerprint[:12])
        digest.update((label + fingerprint).encode())
    digest.update((origin[0] + str(repo) + str(folder) + body).encode())
    token = digest.hexdigest()[:20]
    if verify_only:
        return content, token
    backup = folder / "迁移备份" / token
    print("迁移前确认停写、决定与理由、进度、证据、交接和附件。核验后用 --confirm", token)
    print("原件保留，备份位置", backup)
    return content, token, backup, versions


def backup_files(backup, versions, apply):
    external(backup)
    for label, data in versions.items():
        path = backup / (label + ".md")
        safe(path)
        if exists(path):
            require(path.read_bytes() == data, f"备份有变化，禁止覆盖 {path}")
        elif apply:
            write_new(path, data)


def render_rules(original, values):
    part = template(RULES, values)
    if OLD not in original:
        return original + ("\n\n" if original else "") + part
    # Keep project-specific text. Replace only the old generated navigation and policies.
    require(original.count(OLD) == 1, "早期版本标识重复，请人工融合")
    before, old = original.split(OLD)
    lines = old.splitlines(keepends=True)
    for prefix in ("- 目标｜", "- 地图｜", "- 验证｜"):
        matches = [line for line in lines if line.startswith(prefix)]
        require(len(matches) == 1, "旧规则已定制，请人工融合")
        part = "\n".join(matches[0].rstrip("\r\n") if line.startswith(prefix) else line
                         for line in part.split("\n"))
    # Match the shipped V1.0 block, excluding the three variable fields and main branch.
    normalized = "\n".join(line for line in old.splitlines()[:16]
                           if not line.startswith(("- 目标｜", "- 地图｜", "- 验证｜")))
    normalized = re.sub(r"(工程主线为 )`[^`]+`", r"\1MAIN", normalized)
    require(hashlib.sha256(normalized.encode()).hexdigest() == "e9597a15454accea997d1c0d3ffb3ad5591affcb35f5b139e20d22490245dd47",
            "早期协作段已定制，先人工比较保留专属规则，勿直接覆盖")
    return before + part + "".join(lines[16:])


def location(repo, value):
    path = Path(value)
    require(not path.anchor and "私人区域" not in path.parts and ":" not in value,
            "管理区须为主工程相对路径，禁止指定私人区域")
    folder = Path(os.path.abspath(repo / path))
    require(not folder.is_relative_to(repo) and not repo.is_relative_to(folder)
            and "私人区域" not in folder.parts and folder.name != "主管办公室"
            and ("主管办公室" not in folder.parts or "项目管理" in folder.parts),
            "请指定与工程分离的项目管理目录")
    with management_access(folder, "目录访问和读取"):
        external(folder)
        safe(folder / DESK)
    for parent in folder.parents:
        if parent.name == "主管办公室":
            break  # The legacy private desk is outside our scope.
        require(not exists(parent / DESK), f"上级已有办公桌，请改用并列的管理目录 {parent}")
    return folder / DESK


def navigation(rules, base):
    paths = re.findall(r"^- 助理入口｜从主工程目录定位 `([^`]+)`", rules, re.M)
    require(len(paths) == 1 and f"工程主线为 `{base}`" in rules
            and "workspace-assistant" in rules and "员工" in rules,
            "工程入口不完整或主线变更，需在任务分支核对和修复导航")
    return paths[0]


def recorded_goal(rules):
    block = rules[MARK.search(rules).end():].partition("- 助理入口｜")[0]
    goals = re.findall(r"(?m)^- 目标｜([^\r\n]*)", block)
    require(len(goals) == 1 and goals[0].strip(), "无法确定首次目标，请核对工程规则与原参数")
    return goals[0]


def check_sections(text):
    sections = re.split(r"(?m)^## (.+)$", text)
    bodies = dict(zip(sections[1::2], sections[2::2]))
    require(all(sections[1::2].count(s) == 1 and bodies.get(s, "").strip() for s in SECTIONS),
            "办公桌栏目缺失、重复或内容为空，保留现场并核对备份")
    return sections[0], bodies["主管速览"]


def current_field(section, label):
    # Stop before nested history or examples. Ambiguous fields need a human check.
    section = re.split(r"(?m)^ {0,3}(?:#{1,6}[ \t]|`{3,}|~{3,})", section, maxsplit=1)[0]
    matches = re.findall(rf"(?m)^(?:- )?(?:{label}|\*\*{label}\*\*)[ \t　｜|：:]+([^｜|\n]*)", section)
    if len(matches) == 1 and matches[0].strip():
        return matches[0].strip()
    return "待核实"


@contextmanager
def management_access(folder, operation):
    try:
        yield
    except PermissionError as error:
        raise ValueError(f"请仅附加本项目管理目录 {folder}，核实当前会话的{operation}权限。"
                         f"恢复后复查原入口，不建副本。{error}") from error


def probe_management(folder):
    """Check directory operations without opening the desk for writing."""
    with management_access(folder, "目录访问和列举"):
        external(folder)
        for item in folder.iterdir():
            if re.fullmatch(r"\.office-probe-[0-9a-f]{32}\.tmp", item.name):
                raise ValueError(f"发现可能仍在使用或残留的试写文件 {item}，未再试写。"
                                 "先核实归属和使用状态，仅获准后清理已确认的残留文件。")
    path = folder / f".office-probe-{uuid.uuid4().hex}.tmp"
    payload = uuid.uuid4().bytes
    try:
        stream = path.open("xb")
    except PermissionError as error:
        raise ValueError(f"管理目录无法创建临时文件，试写文件未保存，请核实 {folder} 的写入权限。{error}") from error
    created = os.fstat(stream.fileno())
    try:
        with management_access(folder, "试写文件写入"), stream:
            stream.write(payload)
            stream.flush()
        with management_access(folder, "试写文件回读"):
            require(os.path.samestat(created, path.lstat()), f"试写文件已变化，保留现场 {path}")
            require(path.read_bytes() == payload, f"试写回读不符 {path}")
    finally:
        try:
            require(os.path.samestat(created, path.lstat()), f"试写文件已变化，保留现场 {path}")
            path.unlink()
            require(not exists(path), f"试写文件有残留，请核对 {path}")
        except OSError as error:
            raise ValueError(f"试写文件清理失败或未能确认 {path}，请核实删除权限和残留情况。"
                             f"仅获准后清理该文件，再复查。{error}") from error
    print("管理目录试写、回读和清理成功", folder)


def verify(desk, identity, *, saved=None, probe=False):
    try:
        text = desk.read_text(encoding="utf-8-sig") if saved is None else saved.decode("utf-8-sig")
    except PermissionError as error:
        raise ValueError(f"缺少办公桌读取权限 {desk}。请仅附加 {desk.parent} 并核实文件读取权限。"
                         f"恢复后重读原桌，不创建副本。{error}") from error
    require(project_id(text) == identity, "办公桌身份不符，保留原件，核实独立管理区")
    header, overview = check_sections(text)
    print("办公桌已读取，两处标识一致", desk)
    if header.startswith("# "):
        header = header.partition("\n")[2]
    print("阶段", current_field(header, "阶段"))
    print("下一步", current_field(overview, "下一步"))
    if saved is not None:
        print("管理目录已实际写入，办公桌已创建并回读一致")
    else:
        print("已有办公桌更新待验证，本次未改写正文")
        if not os.access(desk, os.W_OK):
            print("文件写入权限可能受限，请核实", desk)
        if probe:
            probe_management(desk.parent)
        else:
            print("管理目录未试写，写入待验证")
            if not os.access(desk.parent, os.W_OK):
                print("目录写入权限可能受限，请核实", desk.parent)
    print("独立备份状态待核实")


def check_destination(folder, backup=None, versions=None):
    # A retry may already have produced some or all of the verified snapshots.
    if not folder.exists() or not any(folder.iterdir()):
        return
    require(backup and set(folder.iterdir()) == {backup.parent}
            and set(backup.parent.iterdir()) == {backup}
            and set(backup.iterdir()) <= {backup / (k + ".md") for k in versions},
            "管理区非空且无匹配办公桌，请先核实归属或用 --management 另选空目录")


def check_global_ignore(repo):
    # Before git init there is no index. Match common root patterns without writes.
    parent = next(p for p in (repo, *repo.parents) if p.exists())
    config = run(parent, "config", "--path", "--get", "core.excludesFile", allowed=(0, 1))
    path = Path(config.stdout.decode().strip()) if config.returncode == 0 else (
        Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "git/ignore")
    if not path.is_absolute():
        path = repo / path
    if not path.is_file():
        return
    ignored = False
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line or line.startswith("#"):
            continue
        pattern = line.rstrip().removeprefix("!").removeprefix("/").removeprefix("**/")
        if fnmatch(RULES, pattern):
            ignored = not line.startswith("!")
    require(not ignored, f"AGENTS.md 可能被全局忽略，先核实 {path}")


def check_idle(repo, resume):
    for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-apply",
                 "rebase-merge", "sequencer", "BISECT_START", "index.lock"):
        require(not exists(repo / ".git" / name), f"工程有未完成操作 {name}")
    changes = git(repo, "status", "--porcelain", "-z", "--untracked-files=all")
    if resume:
        changes = "".join(item for item in changes.split("\0")
                          if item not in ("A  AGENTS.md", " M AGENTS.md", "M  AGENTS.md", "?? AGENTS.md"))
    require(not changes, "工程有未提交工作，保留现场。先协调安全切换，不自动暂存或另开工位")
    require(run(repo, "check-ignore", "-q", "--", RULES, allowed=(0, 1)).returncode == 1,
            "AGENTS.md 被忽略，先确认项目约定")


def main(a):
    if not a.apply:
        print("仅预览，未写入")
    require(not any(k in os.environ for k in (
        "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE")), "请先退出有 Git 路径覆盖的环境")
    require(not a.probe_management or (a.apply and a.mode == "upgrade" and not a.resume
                                       and not a.migrate_board and not a.confirm),
            "目录试写仅用于已接入项目，获准后单独运行 upgrade --apply --probe-management")
    repo = Path(os.path.abspath(a.repo))
    entry = repo / RULES
    safe(entry)
    require(not (repo / ".git").is_file(),
            "此处不是普通主目录。助理请核实 git worktree list --porcelain 首条主工程路径，员工仅按委派工作")
    safe(repo / ".git", directory=True)
    require(repo.name and "私人区域" not in repo.parts and "主管办公室" not in repo.parts,
            "请指定工程根目录，不能在主管办公室建 Git")
    external(repo.parent)
    for value in (repo.name, a.base, a.goal or "", a.map, a.check, a.management or ""):
        require(not any(c in value for c in ("\r", "\n", "`", "{{", "-->")), "请使用可移植单行文本")
    require(a.base not in ("office", TASK, LEGACY_TASK) and not a.base.startswith("-"), "主线名称冲突")
    run(Path.cwd(), "check-ref-format", "refs/heads/" + a.base)
    base = "refs/heads/" + a.base
    initialized = exists(repo / ".git")
    refs, trees, head, original, current = set(), {}, None, "", None
    if initialized:
        require(Path(git(repo, "rev-parse", "--show-toplevel")) == repo, "请指定原工程根目录")
        refs = set(git(repo, "for-each-ref", "--format=%(refname)").splitlines())
        trees = branches(repo)
        current = trees[repo]
        print(git(repo, "worktree", "list"))
        print(git(repo, "status", "--short", "--branch"))
        if base in refs:
            head = git(repo, "rev-parse", base)
            original = (blob(repo, head, RULES) or b"").decode()
        else:
            require(not refs and current == base, "未找到指定主线，先核实默认分支与已有历史")
    origin_id = project_id(original)
    task = "refs/heads/" + TASK
    legacy_task = "refs/heads/" + LEGACY_TASK
    if not origin_id and legacy_task in refs:
        require(task not in refs, "新旧接入分支同时存在，请先核实归属，不创建新分支")
        task = legacy_task
    task_name = task.removeprefix("refs/heads/")
    active = original
    branch = base
    if not origin_id and task in refs:
        pending = (blob(repo, task, RULES) or b"").decode()
        if project_id(pending):
            active, branch = pending, task
    identity = project_id(active)
    route = navigation(active, a.base) if identity else None
    print("Codex 主目录应为", repo, "主线", a.base, "当前分支", current or "尚未建仓或分离 HEAD")
    print("实际目录设置待核实，工程规则的客户端自动加载待验证")
    print("工程规则路径", entry)
    if identity:
        print("已提交入口", branch, "当前工作副本", current or "分离 HEAD", entry)
        require(entry.is_file(), f"当前工作副本缺少工程规则 {entry}，先核对接入分支")
        actual = entry.read_text(encoding="utf-8")
        print("工程规则已读取", entry)
        require(project_id(actual) == identity and navigation(actual, a.base) == route,
                "当前工作副本缺少匹配入口，先核对当前分支、待集成任务与未提交规则")
        require(not a.resume or a.resume == identity, "续办标识与工程不符")
    desk = location(repo, a.management or (str(Path(route).parent) if route else "../主管办公室/项目管理"))
    relative = Path(os.path.relpath(desk, repo)).as_posix()
    print("仅附加本项目管理目录", desk.parent, "外部办公桌", desk)
    if a.probe_management:
        require(identity and exists(desk), "未识别已接入的双入口，未试写。先核对原桌和独立备份")
    if identity:
        require(route == relative, "工程记录与指定管理区不同，先核实路径及备份")
        if exists(desk) and not a.resume:
            verify(desk, identity, probe=a.probe_management)
            print("主线入口已核对" if branch == base else f"入口仅在 {task_name}，待集成", "复用两份资料")
            return
        require(a.resume == identity, f"找不到原桌，先恢复独立备份。仅确认首次写入中断后可续办 {identity}")
    elif exists(desk):
        raise ValueError("已有未与本工程匹配的办公桌，保留双方。核实项目或指定独立 --management")
    if not head:
        require(a.mode == "new" and (not exists(repo) or all(
            p.name == ".git" or (a.resume and p.name == RULES) for p in repo.iterdir())),
            "仅 new 可建立空项目，禁止覆盖现有文件")
    elif not identity:
        require(a.mode != "new", "已有工程请使用 adopt 或 upgrade")
        require(current in (base, task), "原目录正用于其他任务，不自动切换")
        if task in refs:
            require(current == task and git(repo, "rev-parse", task) == head and a.resume,
                    "同名分支已有工作，核实归属后原地续办")
        if exists(entry) and blob(repo, head, RULES) is None:
            require(a.resume, "有未跟踪或被忽略的 AGENTS.md，请先核实")
    legacy = repo.parent / "助理工位"
    if legacy != repo and legacy not in trees:
        safe(legacy / ".office", directory=True)
        require(not exists(legacy / BOARD), "未登记的助理工位仍有旧看板，请先核实原现场")
    origin = source(repo, base, refs, trees) if head else None
    if not origin:
        require(not a.migrate_board and not a.confirm and OLD not in original
                and (a.mode != "upgrade" or identity), "缺少原看板，请排查旧工位、原设备和独立备份")
    else:
        require(a.mode == "upgrade" and a.migrate_board,
                "检测到旧表。先确认来源和授权，再用 upgrade --migrate-board 预览。原入口仍有效")
    ready = bool(identity)
    goal = a.goal
    if ready and a.resume and not origin:
        recorded = recorded_goal(active)
        require(recorded_goal(actual) == recorded and goal in (None, recorded),
                "续办目标与工程入口不一致，请核对原始 --goal 和现场规则")
        goal = recorded
    identity = identity or a.resume or uuid.uuid4().hex
    require(re.fullmatch("[0-9a-f]{32}", identity), "续办需要核实过的项目标识")
    values = dict(id=identity, project=repo.name, desk=relative, base=a.base,
                  goal=goal or "与主管确认项目目标", map=a.map, check=a.check)
    backup = versions = None
    if origin:
        content, token, backup, versions = migrate(repo, origin, desk.parent, values)
        with management_access(desk.parent, "备份读取"):
            backup_files(backup, versions, False)
    else:
        content = template(DESK, values).encode()
    if ready and a.resume and exists(desk):
        # Explicit recovery compares the initial payload, normal reuse preserves later edits.
        require(a.resume and (not origin or a.confirm == token or not a.apply),
                "续办需核实原始参数与迁移预览")
        with management_access(desk.parent, "办公桌读取"):
            saved = desk.read_bytes().removeprefix(b"\xef\xbb\xbf")
        # Either version may have published the desk after the old rules were committed.
        if saved != content and "workspace-init V1.0 B2 id=" in active:
            content = content.replace(b"<!-- workspace-init V1.1 id=", b"<!-- workspace-init V1.0 B2 id=", 1)
        require(saved == content, "续办内容与预期不符，保留现桌与备份，先核对缺失或后续修改")
        verify(desk, identity)
        print("首次写入已完整，未重复发布")
        return
    with management_access(desk.parent, "目录读取"):
        check_destination(desk.parent, backup, versions)
    rules = active if ready else render_rules(original, values)
    require(project_id(rules) == identity and navigation(rules, a.base) == relative, "规则入口冲突")
    print("复用工程入口" if ready else f"在原目录切至 {task_name}，融合规则，主线待集成" if head
          else "仅建立初始 AGENTS.md 提交")
    print("保留原件。失败时沿用原入口，核对现场后续办。不会合并、清理或上传")
    if not ready:
        print("拟写入的协作段", rules[MARK.search(rules).start():].replace(identity, "首次写入时分配"))
        if entry.is_file():
            entry.read_text(encoding="utf-8")
            print("现有工程规则已读取，拟融合")
        else:
            print("工程规则尚未创建")
        writable(entry, a.apply)
        if initialized:
            check_idle(repo, a.resume)
        else:
            check_global_ignore(repo)
    with management_access(desk.parent, "写入"):
        writable(desk, a.apply)
    if not a.apply:
        print("只读预览，办公桌尚未创建，管理目录未试写。不会读取旧私人办公桌")
        return

    if origin:
        require(a.confirm == token, "确认码不匹配或来源变化，沿用旧表并重新预览")
        with management_access(desk.parent, "备份写入"):
            backup_files(backup, versions, True)
    if not initialized:
        git(Path.cwd(), "init", "-b", a.base, "--", str(repo))
        check_idle(repo, a.resume)
    with management_access(desk.parent, "创建目录和写入"):
        desk.parent.mkdir(parents=True, exist_ok=True)
        external(desk.parent)
        check_destination(desk.parent, backup, versions)
    if not ready:
        check_idle(repo, a.resume)
        print("若首次写入中断，请核对现场与备份。续办标识", identity)
        if head and current != task:
            require(git(repo, "rev-parse", base) == head, "主线变化，请重新预览")
            git(repo, "switch", "--no-overwrite-ignore", "-c", task_name, head)
        check_idle(repo, a.resume)
        safe(entry)
        current_rules = entry.read_text(encoding="utf-8") if exists(entry) else ""
        if a.resume and project_id(current_rules) == identity:
            if "workspace-init V1.0 B2 id=" in current_rules:
                # Compare the exact previous template before resuming an uncommitted entry.
                rules = rules.replace("workspace-init V1.1 id=", "workspace-init V1.0 B2 id=", 1)
                rules = rules.replace("核对项目标识、授权和 Git 现场", "核对 B2 标识、授权和 Git 现场")
                rules = rules.replace("- 助理以工程为主目录，仅附加本项目管理区。权限不足时说明未保存的进度，不建副本。\n", "")
            require(current_rules == rules.replace("\r\n", "\n"), "中断后规则已变化，请人工核对")
            if git(repo, "diff", "--cached", "--name-only"):
                require(git(repo, "show", ":" + RULES).replace("\r\n", "\n") ==
                        current_rules.rstrip("\n"), "暂存规则与现场不同，请人工核对")
        else:
            check_idle(repo, False)
            require(current_rules == original.replace("\r\n", "\n"), "现场规则已变化，请保留并复查")
            if exists(entry):
                entry.write_bytes(rules.encode())
            else:
                write_new(entry, rules.encode())
        require(entry.read_text(encoding="utf-8") == rules.replace("\r\n", "\n"),
                "规则写入后已变化，保留现场")
        git(repo, "add", "--", RULES)
        require(git(repo, "diff", "--cached", "--name-only", "-z") == RULES + "\0",
                "暂存范围有变化，暂停提交")
        git(repo, "diff", "--cached", "--check")
        git(repo, "commit", "-m", "chore(workspace): 接入 V1.1 协作入口", "--", RULES)
        branch = task if head else base
        print(git(repo, "log", "-1", "--oneline"))
    published = blob(repo, branch, RULES).decode()
    require(project_id(published) == identity and navigation(published, a.base) == relative,
            "提交内容有变化，暂停接通")
    actual = entry.read_text(encoding="utf-8")
    require(project_id(actual) == identity and navigation(actual, a.base) == relative,
            "实际工作副本入口变化，请先核对")
    print("工程规则已读取", entry)
    if origin:
        require(migrate(repo, origin, desk.parent, values, verify_only=True) == (content, token),
                "迁移期间来源或附件变化，原入口仍有效")
    try:
        saved = write_new(desk, content)
    except PermissionError as error:
        status = "保存结果未确认" if exists(desk) else "办公桌未保存"
        raise ValueError(f"{status}。工程入口已提交至 {branch}，请核实 {desk.parent} 的创建和清理权限。"
                         f"先复查原桌与备份，确认首次创建中断后才在原命令上加 --resume {identity}。{error}") from error
    verify(desk, identity, saved=saved)
    print("主线已接入" if branch == base else f"仅 {task_name} 有新入口，主线待集成")
    if origin:
        print("校验后只维护外部办公桌。旧表与迁移备份保留，不再双写。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="V1.1 项目办公室。默认只读，受阻时保留原入口和现场")
    parser.add_argument("mode", choices=("new", "adopt", "upgrade"), help="空项目、接管、迁移或核对")
    parser.add_argument("repo", type=Path, help="主工程根目录")
    parser.add_argument("--base", required=True, help="已核实的工程主线")
    parser.add_argument("--management", help="相对主工程的外部目录，默认 ../主管办公室/项目管理")
    parser.add_argument("--goal", help="已确认的目标，首次写入中断后续办沿用已提交目标")
    parser.add_argument("--map", default="从工程根目录核实实际入口", help="已有工程导航")
    parser.add_argument("--check", default="核对两个入口，工程验证方式待核实", help="实际验证方法")
    parser.add_argument("--apply", action="store_true", help="获授权后写入两个入口及必要的本地提交")
    parser.add_argument("--probe-management", action="store_true",
                        help="仅在 upgrade --apply 复查时，获准用独占临时文件验证管理目录，不改办公桌")
    parser.add_argument("--migrate-board", action="store_true", help="获准检查旧工程或协调分支看板")
    parser.add_argument("--confirm", help="迁移预览核验码，确认停写、来源及附件后使用")
    parser.add_argument("--resume", help="仅续办已核实的首次写入中断，传入现场项目标识")
    try:
        main(parser.parse_args())
    except PermissionError as error:
        sys.exit(f"权限受限，请核实对应路径与读写操作。未核验前保留原入口。{error}")
    except (OSError, ValueError) as error:
        sys.exit(f"暂停，保留现场，未核验前沿用原入口。{error}")
