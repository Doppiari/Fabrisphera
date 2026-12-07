# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only development context for Fabrisphera by Doppiari."""

import argparse
import json
import posixpath
import re
import subprocess
import sys
from collections import defaultdict, deque
from hashlib import sha256
from pathlib import Path, PurePosixPath

sys.dont_write_bytecode = True

from .references import links
from .viewer import render

FIELDS = ("inputs", "sources", "contracts", "checks", "gates", "evidence")
IMPORT = re.compile(r"(?m)^\s*(?:-\s+)?(?:ansible\.builtin\.)?import_playbook:\s*([\w.-]+\.yml)\s*(?:#.*)?$")
ROLE = re.compile(r"(?m)^\s*-\s+role:\s*([\w-]+)\s*(?:#.*)?$")
REF = re.compile(r"[\w./-]+", re.ASCII)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def decode(data):
    return json.loads(data, object_pairs_hook=unique_pairs)


def encoded(value):
    return json.dumps(value, indent=2, ensure_ascii=True, sort_keys=True) + "\n"


def fields(value, expected, label):
    require(isinstance(value, dict) and value.keys() == set(expected), f"invalid fields in {label}")


def relative(path):
    require(isinstance(path, str) and REF.fullmatch(path)
            and all(part not in {"", ".", "..", ".git"} for part in path.split("/")),
            f"unsafe repository path {path!r}")
    return path


def ref_parts(ref):
    require(isinstance(ref, str) and ":" in ref, f"expected REPO:path, got {ref!r}")
    repo, path = ref.split(":", 1)
    require(re.fullmatch(r"[a-z][a-z0-9-]*", repo), f"invalid repository id {repo!r}")
    return repo, relative(path)


def safe_file(root, path):
    candidate = root
    for part in relative(path).split("/"):
        candidate = candidate / part
        require(not candidate.is_symlink(), f"symlink in repository path {path!r}")
    require(candidate.is_file(), f"missing regular file {path!r}")
    return candidate


def git(root, *args, missing_head=False):
    result = subprocess.run(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(root), *args],
                          capture_output=True, check=not missing_head)
    if missing_head and result.returncode != 1:
        result.check_returncode()
    return result.stdout


class Workspace:
    def __init__(self, roots, only=None):
        require(len(set(roots.values())) == len(roots), "components share the same directory")
        self.declared_roots = roots
        self.roots = {only: roots[only]} if only else roots
        self.inventory = {}
        self.pathspecs = {}
        self.worktrees = {}
        for repo, root in self.roots.items():
            top = Path(git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve()
            require(root.is_relative_to(top), f"{repo} must be inside a Git worktree")
            self.worktrees[repo] = top
            excluded = sorted(other.relative_to(top).as_posix() for other in roots.values()
                              if other != root and other.is_relative_to(root))
            paths = (".", *(f":(top,exclude,literal){path}" for path in excluded))
            self.pathspecs[repo] = paths
            entries = git(root, "ls-files", "-z", "--stage", "--", *paths).decode("utf-8", "surrogateescape")
            indexed = {}
            for entry in filter(None, entries.split("\0")):
                metadata, path = entry.split("\t", 1)
                mode, _, stage = metadata.split()
                require(stage == "0", f"unmerged path in {repo}: {path!r}")
                indexed[path] = mode
            self.inventory[repo] = indexed

    def file(self, ref):
        repo, path = ref_parts(ref)
        require(repo in self.roots, f"checkout unavailable for {ref}")
        require(self.inventory[repo].get(path) in {"100644", "100755"},
                f"expected indexed regular file {ref}")
        return safe_file(self.roots[repo], path)

    def check_link(self, repo, source, target):
        require(not target.startswith("/"), f"absolute link {target!r}")
        top = self.worktrees[repo]
        prefix = self.roots[repo].relative_to(top).as_posix()
        local = relative(posixpath.normpath(posixpath.join(prefix, posixpath.dirname(source), target)))
        destination = top / local
        owners = [(name, root) for name, root in self.declared_roots.items()
                  if root.is_relative_to(top) and destination.is_relative_to(root)]
        require(owners, f"link outside configured components {target!r}")
        owner, root = max(owners, key=lambda item: len(item[1].parts))
        if owner not in self.roots:
            return False
        self.file(f"{owner}:{destination.relative_to(root).as_posix()}")
        return True

    def state(self):
        result = {}
        for repo, root in self.roots.items():
            # Include tracked edits and the presence of untracked work without exporting names.
            status = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=normal",
                         "--", *self.pathspecs[repo])
            result[repo] = {"head": git(root, "rev-parse", "--verify", "--quiet", "HEAD", missing_head=True).decode().strip(),
                            "dirty": bool(status)}
        return result

    def snapshot(self):
        result = self.state()
        for repo, root in self.roots.items():
            require(result[repo]["head"], f"{repo} has no commit to snapshot")
            paths = self.pathspecs[repo]
            require(not git(root, "ls-files", "-z", "--others", "--exclude-standard", "--", *paths),
                    f"{repo} has untracked paths. Review and stage relevant files before capture")
            # No external diff, textconv or raw private content in the resulting snapshot.
            diff = git(root, "diff", "--no-ext-diff", "--no-textconv", "--binary", "HEAD", "--", *paths)
            index = git(root, "diff", "--cached", "--no-ext-diff", "--no-textconv", "--binary", "HEAD", "--", *paths)
            result[repo]["tracked_diff_sha256"] = sha256(diff).hexdigest()
            result[repo]["index_diff_sha256"] = sha256(index).hexdigest()
        return result


def load_contract(workspace, data):
    fields(data, ("version", "name", "repositories", "routes", "interfaces"), "context")
    require(isinstance(data["name"], str) and data["name"].strip(), "missing workspace name")
    require(type(data["version"]) is int and data["version"] == 1, "unsupported context version")
    require(isinstance(data["routes"], dict) and data["routes"], "routes must be a nonempty object")
    require(isinstance(data["interfaces"], list), "interfaces must be an array")
    for route, record in data["routes"].items():
        require(re.fullmatch(r"[a-z][a-z-]+", route), f"invalid route id {route!r}")
        fields(record, ("summary", *FIELDS), route)
        require(isinstance(record["summary"], str) and record["summary"].strip(), f"empty summary in {route}")
        for field in FIELDS:
            refs = record[field]
            require(isinstance(refs, list), f"{route}.{field} must be an array")
            for ref in refs:
                check_reference(workspace, data, ref)
            require(len(set(refs)) == len(refs), f"duplicate reference in {route}.{field}")
        require(all(record[key] for key in ("inputs", "sources", "checks")), f"incomplete route {route}")
    authorities = set()
    for entry in data["interfaces"]:
        fields(entry, ("authority", "consumers", "test", "summary"), "interface")
        authority = entry["authority"]
        check_reference(workspace, data, authority)
        require(authority not in authorities, f"duplicate interface authority {authority}")
        authorities.add(authority)
        check_reference(workspace, data, entry["test"])
        require(isinstance(entry["summary"], str) and entry["summary"].strip(), "missing interface summary")
        require(isinstance(entry["consumers"], list) and entry["consumers"], f"no consumers for {authority}")
        for ref in entry["consumers"]:
            check_reference(workspace, data, ref)
        require(authority not in entry["consumers"] and len(set(entry["consumers"])) == len(entry["consumers"]),
                f"duplicate or self consumer for {authority}")
    return data


def check_reference(workspace, data, ref):
    repo, _ = ref_parts(ref)
    require(repo in data["repositories"], f"unknown repository {repo!r}")
    if repo in workspace.roots:
        try:
            workspace.file(ref)
        except ValueError as exc:
            raise ValueError(f"{ref}: {exc}") from exc


def validate_docs(workspace, data, all_entries):
    total = 0
    for repo in workspace.roots:
        spec = data["repositories"][repo]
        entry = spec["entry"]
        if entry not in workspace.inventory[repo] and not all_entries:
            continue
        readme = workspace.file(f"{repo}:README.md").read_text()
        if entry != "README.md":
            require(any(target == entry for _, target in links(readme)),
                    f"{repo}:README.md has no development entry point")
        for path in [entry, *spec["docs"]]:
            body = workspace.file(f"{repo}:{path}").read_text()
            for number, target in links(body):
                try:
                    if workspace.check_link(repo, path, target):
                        total += 1
                except ValueError as exc:
                    raise ValueError(f"{repo}:{path}:{number}: {exc}") from exc
    return total


def classify(path):
    parts = PurePosixPath(path).parts
    if parts[0] == "roles":
        return f"Role / {parts[1]}"
    if parts[:2] == (".github", "workflows"):
        return "CI"
    if parts[0] in {"tests", "scripts"} or path in {"verify.sh", "gate.sh"}:
        return "Validation and utilities"
    if parts[:2] == ("docs", "adr"):
        return "Architecture decisions"
    return parts[0] if len(parts) > 1 else "Repository root"


def system_map(workspace, data):
    nodes, edges = [], []
    for repo, entries in workspace.inventory.items():
        for path, mode in sorted(entries.items()):
            # Include indexed names only. Links and gitlinks are never opened.
            ref = f"{repo}:{path}"
            nodes.append({"id": ref, "repo": repo, "path": path, "group": classify(path), "mode": mode})
            if (mode not in {"100644", "100755"}
                    or not path.startswith("playbooks/") or not path.endswith(".yml")):
                continue
            source = workspace.file(ref).read_text()
            targets = [(f"{repo}:playbooks/{name}", "literal import") for name in IMPORT.findall(source)]
            targets.extend((f"{repo}:roles/{name}/tasks/main.yml", "literal role") for name in ROLE.findall(source))
            for target, relation in sorted(set(targets)):
                workspace.file(target)
                edges.append({"from": ref, "to": target, "kind": relation})
    for interface in data["interfaces"]:
        for consumer in interface["consumers"]:
            edges.append({"from": consumer, "to": interface["authority"], "kind": "reviewed mapping",
                          "test": interface["test"], "summary": interface["summary"]})
    return {"version": 1, "name": data["name"], "repositories": workspace.state(), "nodes": nodes, "edges": edges,
            "routes": data["routes"]}


def affected(graph, refs):
    reverse = defaultdict(list)
    for edge in graph["edges"]:
        reverse[edge["to"]].append(edge)
    seen = set(refs)
    queue = deque(refs)
    while queue:
        for edge in reverse[queue.popleft()]:
            consumer = edge["from"]
            if consumer not in seen:
                seen.add(consumer)
                queue.append(consumer)
    routes = {}
    for key, route in graph["routes"].items():
        exact = sorted(seen.intersection(ref for field in FIELDS for ref in route[field]))
        # Same role is an inference. It selects a route without asserting a dependency.
        role_sources = {(repo, path.split("/")[1]) for repo, path in map(ref_parts, route["sources"])
                        if path.startswith("roles/")}
        inferred = []
        for ref in refs:
            repo, path = ref_parts(ref)
            if path.startswith("roles/") and (repo, path.split("/")[1]) in role_sources and ref not in exact:
                inferred.append(ref)
        if exact or inferred:
            routes[key] = {"matched": exact, "inferred": inferred, **route}
    relations = [edge for edge in graph["edges"] if edge["to"] in seen]
    return {"changed": refs, "consumers": sorted(seen.difference(refs)), "relationships": relations,
            "repositories": sorted({ref_parts(ref)[0] for ref in seen}), "routes": routes,
            "scope": "Literal playbook links and reviewed interfaces. Same-role matches are hints."}


def configuration(data, base):
    require(isinstance(data, dict) and isinstance(data.get("repositories"), dict)
            and data["repositories"], "workspace requires repositories")
    roots = {}
    for repo, spec in data["repositories"].items():
        ref_parts(f"{repo}:README.md")
        fields(spec, ("checkout", "entry", "docs"), repo)
        checkout = spec["checkout"]
        require(checkout == "." or (isinstance(checkout, str)
                and re.fullmatch(r"[A-Za-z0-9_.-]+", checkout) and checkout != ".."),
                f"invalid checkout name for {repo}")
        relative(spec["entry"])
        require(isinstance(spec["docs"], list), f"invalid docs for {repo}")
        for path in spec["docs"]:
            relative(path)
        directory = base / checkout
        require(not directory.is_symlink(), f"symbolic link in checkout for {repo}")
        roots[repo] = directory.resolve()
    return roots


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=Path("workspace.json"))
    parser.add_argument("--base", type=Path, default=Path.cwd())
    parser.add_argument("--root", action="append", default=[], metavar="REPO=PATH",
                        help="override a checkout. Keys: bootstrap, platform, evidence")
    parser.add_argument("--only", metavar="REPO", help="explicit single-checkout validation")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="validate routes, links and static graph")
    check.add_argument("--all-entries", action="store_true", help="require DEVELOPMENT.md in every checkout")
    check.add_argument("--against", type=Path, help="compare a previously generated map JSON")
    route = sub.add_parser("route", help="print the reading and validation list for a task")
    route.add_argument("task", nargs="?")
    impact = sub.add_parser("impact", help="find direct and transitive consumers of indexed paths")
    impact.add_argument("paths", nargs="+", metavar="REPO:path")
    sub.add_parser("map", help="emit graph JSON")
    html = sub.add_parser("html", help="emit the offline graph viewer")
    html.add_argument("--from-dir", type=Path, help="directory containing the generated HTML, for local links")
    sub.add_parser("state", help="emit current revisions and release evidence pointers")
    sub.add_parser("snapshot", help="emit exact Git state for a companion handover")
    sub.add_parser("resume", help="check a saved snapshot from stdin against current Git state")
    args = parser.parse_args()
    try:
        data = decode(args.catalog.read_text())
        roots = configuration(data, args.base)
        overridden = set()
        for override in args.root:
            repo, sep, path = override.partition("=")
            require(sep and repo in roots and path, "--root expects configured-repo=PATH")
            require(repo not in overridden, f"repeated root for {repo}")
            roots[repo] = Path(path).resolve()
            overridden.add(repo)
        if args.only:
            require(args.only in roots, f"unknown repository {args.only!r}")
        workspace = Workspace(roots, args.only)
        roots = workspace.roots
        load_contract(workspace, data)
        if args.command == "route":
            require(args.task is None or args.task in data["routes"], f"unknown route {args.task!r}")
            info = data["routes"][args.task] if args.task else {
                name: item["summary"] for name, item in data["routes"].items()}
            print(encoded(info), end="")
        elif args.command == "state":
            print(encoded({"repositories": workspace.state(), "authorities": data["routes"].get("release"),
                           "qualification": "Consult existing gate evidence for the frozen candidate."}), end="")
        elif args.command in {"snapshot", "resume"}:
            current = {"version": 1, "repositories": workspace.snapshot()}
            if args.command == "resume":
                saved = decode(sys.stdin.read(65537))
                require(encoded(saved) == encoded(current), "stale or incompatible handover snapshot")
                print("Handover snapshot matches current Git state. Review the handover and evidence.")
            else:
                print(encoded(current), end="")
        else:
            graph = system_map(workspace, data)
            if args.command == "check":
                require(not (args.only and args.all_entries), "--all-entries requires every checkout")
                count = validate_docs(workspace, data, args.all_entries)
                if args.against:
                    require(args.against.read_bytes() == encoded(graph).encode(), "generated map is stale")
                print(f"Context valid for {', '.join(roots)}: {len(graph['routes'])} routes, "
                      f"{len(graph['nodes'])} indexed paths, {len(graph['edges'])} edges, {count} local links")
                if args.only:
                    print("Sibling paths and entry points were skipped")
            elif args.command == "impact":
                for ref in args.paths:
                    workspace.file(ref)
                print(encoded(affected(graph, args.paths)), end="")
            elif args.command == "html":
                print(render(graph, roots, args.from_dir), end="")
            else:
                print(encoded(graph), end="")
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(f"context: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
