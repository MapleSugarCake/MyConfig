"""V1.1.1 project office setup. All actions are previews unless --apply is given."""
import argparse
from contextlib import contextmanager
from fnmatch import fnmatch
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

ASSETS = Path(__file__).resolve().parents[1] / "assets/templates"
RULES = "AGENTS.md"
DESK = "办公桌.md"
MARK = re.compile(r"(?:\A\ufeff|^)<!-- workspace-init id=([0-9a-f]{32}) -->\r?$", re.M)
INITIAL = {
    "new": dict(stage="讨论中", accepted="暂无验收", question="首个可验收场景",
                delivery="暂无业务交付", next="确认首个场景和边界，未获执行授权前继续讨论",
                scope="待明确预期、须保留的行为、本轮不做的事及验收动作。",
                task="确认首个场景", decision="暂无业务决定", handoff="仅完成筹建，尚未开始业务开发。"),
    "adopt": dict(stage="接管盘点中，业务阶段待核实", accepted="待核实", question="既有授权与未决事项待核实",
                  delivery="已有成果与证据待核实", next="核实现有成果、未完成工作、决定依据及授权",
                  scope="对照 README、工程、Git 和验证证据盘点，验收情况待核实。",
                  task="盘点工程与未完成工作", decision="既有决定待复核",
                  handoff="先核对本地主线与历史，逐项补记盘点和授权。已有代码不能证明已验收。"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(root, *args, allowed=(0,), data=None, env=None):
    result = subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.quotePath=false", "-C", str(root), *args],
        capture_output=True, input=data, env={**os.environ, "GIT_NO_LAZY_FETCH": "1", **(env or {})},
    )
    if result.returncode not in allowed:
        raise ValueError((result.stderr or result.stdout).decode(errors="replace").strip()
                         or f"git {args[0]} 失败")
    return result


def git(root, *args, allowed=(0,)):
    return run(root, *args, allowed=allowed).stdout.decode().rstrip("\n")


def exists(path):
    try:
        path.lstat()
        return True
    except (FileNotFoundError, NotADirectoryError):
        return False


def safe(path, *, directory=False):
    for p in (*reversed(path.parents), path):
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
            f"管理区必须在所有 Git 仓库之外，冲突位置 {p}")


def snapshot(path):
    safe(path)
    if not exists(path):
        return None
    info = path.stat()
    return path.read_bytes(), info.st_dev, info.st_ino, info.st_mode, info.st_mtime_ns, info.st_ctime_ns


def matches(path, data):
    current = snapshot(path)
    return current is not None and current[0] == data


def replace_existing(temp, path):
    if os.name == "nt":
        # ReplaceFile preserves the destination's ACL and named streams. Never ignore merge errors.
        import ctypes
        replace = ctypes.WinDLL("kernel32", use_last_error=True).ReplaceFileW
        replace.argtypes = [ctypes.c_wchar_p] * 3 + [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]
        if not replace(str(path), str(temp), None, 0, None, None):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        os.replace(temp, path)


def write_file(path, data, previous=None):
    safe(path)
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
    owned = os.fstat(fd)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(fd)
        safe(temp)
        require(os.path.samestat(owned, temp.stat()) and temp.read_bytes() == data,
                f"写入不完整，未发布 {path}")
        if previous is not None:
            if os.name != "nt":
                old = path.stat()
                if (owned.st_uid, owned.st_gid) != (old.st_uid, old.st_gid):
                    os.chown(temp, old.st_uid, old.st_gid)
                shutil.copystat(path, temp)
            require(snapshot(path) == previous, f"原件已变化，暂停替换 {path}")
            replace_existing(temp, path)
        elif os.name == "nt":
            temp.rename(path)
        else:
            os.link(temp, path)
    finally:
        if exists(temp) and os.path.samestat(owned, temp.lstat()):
            temp.unlink()
    try:
        saved = path.read_bytes()
    except OSError as error:
        raise ValueError(f"保存结果未确认，无法回读 {path}。核实读取权限后复查原件，勿重复写入。{error}") from error
    require(saved == data, f"保存结果未确认，回读不一致，请核对 {path}")


def template(name, values):
    text = (ASSETS / (name + ".tmpl")).read_text(encoding="utf-8")
    return re.sub(r"{{(\w+)}}", lambda m: values[m[1]], text)


def project_id(text):
    ids = MARK.findall(text)
    require(len(ids) <= 1 and len(re.findall(r"<!--\s*workspace-init", text, re.I)) == len(ids),
            "项目标识陌生、缺损或重复，保留原入口并核实归属")
    return ids[0] if ids else None


def check_primary(repo):
    first = git(repo, "worktree", "list", "--porcelain", "-z").split("\0", 1)[0]
    require(Path(first.removeprefix("worktree ")) == repo, "请从 worktree list 首条给出的主工程根目录运行")


def blob(repo, ref, name):
    entry = git(repo, "ls-tree", ref, "--", name)
    if not entry:
        return None
    require(entry.startswith(("100644 ", "100755 ")), f"来源不是普通文件 {ref} {name}")
    return run(repo, "show", f"{ref}:{name}").stdout


def location(repo, value):
    path = Path(value)
    require(not path.anchor and "私人区域" not in path.parts and ":" not in value,
            "管理区须为主工程相对路径，禁止指定私人区域")
    require(value == value.strip() and all(not x.endswith((" ", ".")) for x in path.parts if x != ".."),
            "请提供明确的管理区路径")
    require(all(prev == ".." for prev, part in zip(path.parts, path.parts[1:]) if part == ".."),
            "管理区路径不可通过中间目录回退")
    folder = Path(os.path.abspath(repo / path))
    parts = folder.parts
    if "主管办公室" in parts:
        start = parts.index("主管办公室")
        require(parts.count("主管办公室") == 1 and parts[start:start+2] == ("主管办公室", "项目管理"),
                "主管办公室内仅允许直属的项目管理区及其子目录")
    require(not folder.is_relative_to(repo) and not repo.is_relative_to(folder) and "私人区域" not in parts,
            "请指定与工程分离的项目管理目录")
    check_boundary(folder)
    return folder / DESK


def is_receipt(name):
    return fnmatch(name, ".workspace-init-*.tmp")


def check_boundary(folder):
    with management_access(folder, "目录访问和读取"):
        external(folder)
        safe(folder / DESK)
    # Inspect only direct marker names. A supervisor's own drafts are not project records.
    for parent in folder.parents:
        if parent.name == "主管办公室" or not exists(parent):
            continue
        try:
            with os.scandir(parent) as entries:
                occupied = any(is_receipt(item.name) for item in entries)
            require(not occupied and not exists(parent / DESK),
                    f"上级已有办公桌或待发布凭据 {parent}，请核实归属并选用并列管理目录")
        except OSError as error:
            raise ValueError(f"无法核实上级管理区归属 {parent}，请先核实访问权限。{error}") from error


def check_area(folder, pending=None, data=None):
    check_boundary(folder)
    with management_access(folder, "目录读取"):
        items = list(folder.iterdir()) if exists(folder) else []
        if pending is None:
            require(not items, f"管理区非空 {folder}，先核实归属或另选独立空目录")
            return
        require(any(is_receipt(item.name) for item in items),
                f"缺少首次中断凭据 {folder}，请核实原目录及独立备份，禁止重建空桌")
        require(pending in items, f"凭据与续办参数不匹配 {folder}，请核实原命令、标识与基线")
        safe(pending)
        require(pending.read_bytes() == data, f"待发布内容不匹配 {pending}，请核实原件和备份")
        require(len(items) == 1, f"管理目录出现额外资料 {folder}，请核实归属并保留原件，暂不发布")


def navigation(rules, base):
    paths = re.findall(r"^- 助理入口｜从主工程目录定位 `([^`]+)`", rules, re.M)
    require(len(paths) == 1 and f"工程主线为 `{base}`" in rules
            and "workspace-assistant" in rules and "员工" in rules,
            "工程入口不完整或主线变更，需在任务分支核对和修复导航")
    return paths[0]


@contextmanager
def management_access(folder, operation):
    try:
        yield
    except PermissionError as error:
        raise ValueError(f"请仅附加本项目管理目录 {folder}，核实当前会话的{operation}权限。"
                         f"恢复后复查原入口，不建副本。{error}") from error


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


def verify_desk(desk, identity):
    with management_access(desk.parent, "办公桌读取"):
        text = desk.read_text(encoding="utf-8-sig")
    require(project_id(text) == identity, "办公桌身份不符，保留原件，核实独立管理区")
    print("办公桌已读取，两处标识一致", desk)
    print("管理目录未试写，已有办公桌更新待验证。本次未改写正文")


def describe(options):
    fields = {}
    for key in ("goal", "map", "check"):
        value = getattr(options, key)
        require(len(value.splitlines()) == 1 and not any(c in value for c in "\r\n\0"),
                "说明须为单行文本")
        fields[key] = value.strip()
        require(fields[key], "说明不能为空")
    return fields


def render(repo, relative, a, identity, original, fields):
    values = dict(INITIAL[a.mode], **fields, project=repo.name, id=identity, desk=relative, base=a.base)
    block = template(RULES, values)
    desktop = template(DESK, values)
    for generated in (block, desktop):
        require(project_id(generated) == identity and "{{" not in generated, "模板或项目身份异常")
        require(all(line == line.rstrip() for line in generated.splitlines()), "生成内容含行尾空白")
    rules = original + ("\n\n" if original else "") + block
    require(project_id(rules) == identity and navigation(rules, a.base) == relative,
            "工程入口冲突，保留原规则并人工核对")
    return rules, desktop.encode()


def publish(pending, desk, data):
    # The pending file is the only recovery evidence. Consume it without overwriting.
    safe(pending)
    require(pending.read_bytes() == data, "待发布内容已变化，请核实")
    try:
        if os.name == "nt":
            pending.rename(desk)
        else:
            os.link(pending, desk)
            pending.unlink()
    except OSError as error:
        status = "保存结果未确认" if exists(desk) else "办公桌未保存"
        raise ValueError(f"{status}，核实 {desk.parent} 发布和清理权限，保留现场。{error}") from error
    try:
        saved = desk.read_bytes()
    except OSError as error:
        raise ValueError(f"保存结果未确认，无法回读 {desk}。恢复读取权限后重读原件。{error}") from error
    require(saved == data, f"保存结果未确认，回读不一致，请核对 {desk}")
    print("办公桌已创建并回读一致", desk)


def current_head(repo, base):
    require(git(repo, "symbolic-ref", "-q", "HEAD", allowed=(0, 1)) == base,
            "当前为其他分支或分离 HEAD，请核实主线，不自动切换")
    return git(repo, "rev-parse", "--verify", "--quiet", base, allowed=(0, 1)) or None


def loading(repo, base, size):
    override = repo / "AGENTS.override.md"
    if exists(override):
        print("发现覆盖文件", override, "可能优先加载，请核实有效规则")
    print(f"工程规则 {size} 字节。长规则可能被截断，客户端自动加载待验证，自动接任待验证。")
    print(f"$workspace-assistant 请从 {repo} 的 {base}:{RULES} 核实本项目的办公桌，恢复停点、撤销项和完整授权限制。")


def check_rule_diff(repo, initialized, original, rules):
    # Compare two single-path trees. Keep the real path, attributes and Git
    # configuration, but write neither objects nor an index in the target.
    with tempfile.TemporaryDirectory(prefix="office-diff-") as scratch:
        root = repo if initialized else Path(scratch)
        if not initialized:
            run(root, "init", "-q", "--template=")
        objects = Path(scratch) / "objects"
        objects.mkdir()
        env = {"GIT_OBJECT_DIRECTORY": str(objects)}

        def tree(content):
            record = b""
            if content is not None:
                oid = run(root, "hash-object", "-w", "--stdin", data=content, env=env).stdout.strip()
                record = b"100644 blob " + oid + b"\t" + RULES.encode() + b"\n"
            return run(root, "mktree", data=record, env=env).stdout.decode().strip()

        run(root, "diff", "--check", "--no-color", tree(original), tree(rules), "--", RULES, env=env)


def preflight(repo, initialized, working, original, rules):
    root = next(p for p in (repo, *repo.parents) if p.exists())
    for role in ("AUTHOR", "COMMITTER"):
        run(root, "var", f"GIT_{role}_IDENT")
    attrs = {}
    if initialized:
        flag = git(repo, "ls-files", "-v", "--", RULES)
        require(not flag or flag.startswith("H "), "AGENTS.md 索引标志异常，请核对 skip-worktree 或 assume-unchanged")
        lines = git(repo, "check-attr", "filter", "working-tree-encoding", "text", "eol", "crlf", "--", RULES)
        attrs = dict(line.split(": ", 2)[1:] for line in lines.splitlines())
        require(all(attrs[k] in ("unspecified", "unset") for k in ("filter", "working-tree-encoding")),
                "工程入口有自定义过滤或编码，请先核实")
        # Compute the filtered object ID without writing an object. Git can defer
        # safecrlf errors until add, so check the checkout direction separately.
        oid = run(repo, "hash-object", "--stdin", "--path=" + RULES, data=working).stdout
        plain = run(repo, "hash-object", "--stdin", data=rules).stdout
        require(oid == plain, "Git 将转换规则内容，请先核实换行策略")
    else:
        check_global_ignore(repo)

    def config(name):
        return git(root, "config", "--get", name, allowed=(0, 1)).lower()

    enabled = ("true", "yes", "on", "1")
    if config("core.safecrlf") in enabled:
        auto = config("core.autocrlf")
        eol = attrs.get("eol", "unspecified")
        text = attrs.get("text", "unspecified")
        if text == "unspecified":
            text = attrs.get("crlf", "unspecified")
        if text != "unset" and eol not in ("lf", "crlf") and text != "input":
            if auto in enabled:
                eol = "crlf"
            elif auto != "input" and text in ("set", "auto"):
                eol = config("core.eol") or "native"
                if eol == "native":
                    eol = "crlf" if os.name == "nt" else "lf"
        require(text == "unset" or eol != "crlf", "严格 CRLF 策略拒绝 LF 规则，请先核实目标仓库设置")

    check_rule_diff(repo, initialized, original, rules)


def parents(repo, tip):
    # Inspect the commit itself, including parents hidden by a shallow history.
    header = run(repo, "cat-file", "commit", tip).stdout.partition(b"\n\n")[0]
    return [line[7:].decode() for line in header.splitlines() if line.startswith(b"parent ")]


def verify_commit(repo, base, head, rules, working, mode):
    tip = current_head(repo, base)
    require(tip and parents(repo, tip) == ([head] if head else []), "初始化提交的父提交或基线变化")
    if head:
        paths = git(repo, "diff-tree", "--no-renames", "-r", "--name-only", "-z", head, tip)
    else:
        paths = git(repo, "ls-tree", "-r", "--name-only", "-z", tip)
    require(paths == RULES + "\0", "初始化提交混入其他变化，暂停发布")
    require(git(repo, "ls-tree", tip, "--", RULES).startswith(mode + " ")
            and blob(repo, tip, RULES) == rules and matches(repo / RULES, working),
            "实际入口、权限模式或内容变化，暂停发布")
    check_idle(repo, False)
    require(current_head(repo, base) == tip, "主线已变化，暂停发布")
    return tip


def verify_index(repo, expected, mode):
    require(git(repo, "diff", "--cached", "--no-renames", "--name-only", "-z") == RULES + "\0"
            and git(repo, "ls-files", "--stage", "--", RULES).startswith(mode + " ")
            and run(repo, "show", ":" + RULES).stdout == expected, "暂存范围、模式或规则已变化，暂停提交")


def main(a):
    if not a.apply:
        print("仅预览，未写入")
    require(not any(k in os.environ for k in (
        "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE")), "请先退出有 Git 路径覆盖的环境")
    fields = describe(a)
    repo = Path(os.path.abspath(a.repo))
    entry = repo / RULES
    require(repo.name and all(not part.endswith((" ", ".")) for part in repo.parts)
            and not {"私人区域", "主管办公室"}.intersection(repo.parts),
            "请指定工程根目录，不能在主管办公室建 Git")
    safe(entry)
    require(not (repo / ".git").is_file(), "请从主工程根目录运行，先核对 git worktree list")
    safe(repo / ".git", directory=True)
    external(repo.parent)
    for value in (str(a.repo), a.base, a.management or "", *fields.values()):
        require(not any(c in value for c in ("\r", "\n", "`", "{{", "-->", "<!--")),
                "输入不能含换行、反引号、模板占位或注释标记")
    require(a.management is None or a.management, "管理区路径不能为空")
    require(a.base != "HEAD" and not a.base.startswith("-"), "主线名称冲突")
    base = "refs/heads/" + a.base
    run(Path.cwd(), "check-ref-format", base)
    if a.resume is not None:
        require(re.fullmatch("[0-9a-f]{32}", a.resume), "请使用首次写入时的完整续办标识")
    initialized = exists(repo / ".git")
    head = None
    if initialized:
        require(Path(git(repo, "rev-parse", "--show-toplevel")) == repo, "请指定原工程根目录")
        check_primary(repo)
        print(git(repo, "worktree", "list"))
        print(git(repo, "status", "--short", "--branch"))
        head = current_head(repo, base)
        if not head:
            require(not git(repo, "for-each-ref", "--count=1", "--format=%(refname)"),
                    "未找到指定主线，先核实默认分支与已有历史")
    print("工程主目录", repo, "本地主线", a.base, "基准", head or "空仓库")
    print("实际目录设置待核实，工程规则的客户端自动加载待验证，独立备份状态待核实")
    print("工程规则路径", entry)
    previous = snapshot(entry)
    actual = previous[0] if previous else b""
    if previous:
        print("工程规则已读取", entry)
    active = (blob(repo, head, RULES) or b"").decode() if head else ""
    identity = project_id(active)
    route = navigation(active, a.base) if identity else None
    if identity:
        text = actual.decode()
        require(project_id(text) == identity and navigation(text, a.base) == route,
                "当前工作副本缺少匹配入口，请核对未提交规则")
    desk = location(repo, a.management or (str(Path(route).parent) if route else "../主管办公室/项目管理"))
    relative = Path(os.path.relpath(desk, repo)).as_posix()
    print("仅附加本项目管理目录", desk.parent, "外部办公桌", desk)
    if identity:
        require(route == relative, "工程记录与指定管理区不同，先核实路径及备份")
        if exists(desk):
            require(not a.resume, "办公桌已存在，不再续办。请助理核实原件")
            verify_desk(desk, identity)
            loading(repo, a.base, len(actual))
            print("本地主线已接入")
            return
        require(a.resume == identity, "缺少原桌，请恢复独立备份。只有首次初始化中断且凭据仍在才可续办")
        lineage = parents(repo, head)
        require(len(lineage) == (0 if a.mode == "new" else 1), "续办提交类型不符，请核实独立备份")
        head = lineage[0] if lineage else None
    require(not exists(desk), "已有其他办公桌，请核实归属")
    if a.mode == "new":
        require(not head and (not exists(repo) or all(
            p.name == ".git" or (a.resume and p.name == RULES) for p in repo.iterdir())),
            "仅 new 可建立空项目，已有工程请使用 adopt")
    else:
        require(head, "adopt 需要已有主线提交")
    original = blob(repo, head, RULES) if head else None
    mode = git(repo, "ls-tree", head, "--", RULES).split()[0] if original is not None else "100644"
    key = a.resume or uuid.uuid4().hex
    rules, data = render(repo, relative, a, key, (original or b"").decode(), fields)
    expected = rules.encode()
    # Preserve checkout line endings in the existing prefix. Git may store LF.
    suffix = expected[len(original or b""):]
    prefix = actual.removesuffix(suffix) if a.resume else actual
    require(prefix.replace(b"\r\n", b"\n") == (original or b"").replace(b"\r\n", b"\n"),
            "现场规则或续办参数已变化，请保留并复查原件及独立备份")
    working = prefix + suffix
    binding = "\0".join((str(repo), str(desk), a.mode, base, head or "", rules)).encode()
    digest = hashlib.sha256(binding + b"\0" + working + b"\0" + data).hexdigest()
    pending = desk.with_name(f".workspace-init-{key}-{digest}.tmp")
    check_area(desk.parent, pending if a.resume else None, data)
    if identity:
        verify_commit(repo, base, head, expected, working, mode)
    else:
        prepared = bool(a.resume and actual == working)
        if initialized:
            check_idle(repo, prepared)
            if prepared and git(repo, "diff", "--cached", "--name-only"):
                verify_index(repo, expected, mode)
        if not prepared:
            require((previous is not None) == (original is not None) and actual == prefix,
                    "现场规则已变化，请保留并复查")
        writable(entry, a.apply)
        print("已知禁止直提或必须评审时只做预览，遵循项目审批路径。")
        print("仅提交 AGENTS.md，保留原规则", len(original or b""), "字节。拟追加")
        print(rules[MARK.search(rules).start():].replace(key, "首次写入时分配"))
        print("本轮目标仅写外部办公桌", fields["goal"])
        print("须确认允许本地主线初始化。远端保护、运行时权限、钩子和新仓库配置待核实。")
        preflight(repo, initialized, working, original, expected)
    loading(repo, a.base, len(expected))
    with management_access(desk.parent, "创建和写入"):
        writable(desk, a.apply)
    if not a.apply:
        print("管理目录未试写，办公桌尚未创建。目标主线", a.base)
        return

    if not initialized:
        check_area(desk.parent)
        require(not exists(repo) or not any(repo.iterdir()), "目标目录已变化")
        git(Path.cwd(), "init", "-b", a.base, "--", str(repo))
        check_idle(repo, False)
        preflight(repo, True, working, original, expected)
    if not a.resume:
        require(current_head(repo, base) == head and snapshot(entry) == previous, "主线或原件已变化")
        check_idle(repo, False)
        with management_access(desk.parent, "创建目录和写入"):
            check_area(desk.parent)
            desk.parent.mkdir(parents=True, exist_ok=True)
            check_area(desk.parent)
            write_file(pending, data)
    print("已回读待发布文件，办公桌尚未发布。" if a.resume else "管理目录已写入待发布文件并回读。",
          "中断后核对现场，原参数加 --resume", key, flush=True)
    if not identity:
        require(current_head(repo, base) == head, "主线变化，请重新核实")
        check_idle(repo, prepared)
        check_area(desk.parent, pending, data)
        require(snapshot(entry) == previous, "现场规则已变化，请保留并复查")
        if not prepared:
            write_file(entry, working, previous)
        check_idle(repo, True)
        if git(repo, "diff", "--cached", "--name-only"):
            verify_index(repo, expected, mode)
        require(matches(entry, working), "工程规则已变化，保留现场")
        git(repo, "add", "--", RULES)
        git(repo, "diff", "--cached", "--check")
        check_idle(repo, True)
        check_area(desk.parent, pending, data)
        require(matches(entry, working) and current_head(repo, base) == head, "提交前规则或主线变化")
        verify_index(repo, expected, mode)
        git(repo, "commit", "-m", "chore(workspace): 初始化 AI 项目办公室", "--", RULES)
    print("当前本地主线提交", git(repo, "rev-parse", base), "办公桌尚未发布，不自动回退。")
    tip = verify_commit(repo, base, head, expected, working, mode)
    print("工程规则已提交并回读", tip, entry)
    check_area(desk.parent, pending, data)
    publish(pending, desk, data)
    print("本地主线已接入", a.base, tip)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="V1.1.1 项目办公室。默认仅预览", allow_abbrev=False)
    parser.add_argument("mode", choices=("new", "adopt"), help="新建空项目或首次接管已有工程")
    parser.add_argument("repo", type=Path, help="主工程根目录")
    parser.add_argument("--base", required=True, help="已核实的工程主线")
    parser.add_argument("--management", help="相对主工程的外部目录，默认 ../主管办公室/项目管理")
    parser.add_argument("--goal", default="与主管确认项目目标", help="仅写入外部办公桌的本轮目标")
    parser.add_argument("--map", default="从工程根目录核实实际入口", help="已有工程导航")
    parser.add_argument("--check", default="核对两个入口，工程验证方式待核实", help="实际验证方法")
    parser.add_argument("--apply", action="store_true", help="获准后写入外部办公桌并在目标本地主线仅提交 AGENTS.md")
    parser.add_argument("--resume", help="原参数续办同一次首次写入中断，须有匹配的待发布文件")
    try:
        main(parser.parse_args())
    except PermissionError as error:
        sys.exit(f"权限受限，请核实对应路径与读写操作。未核验前保留原入口。{error}")
    except (OSError, ValueError) as error:
        sys.exit(f"暂停，保留现场，未核验前沿用原入口。{error}")
