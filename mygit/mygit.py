import argparse
import os
import configparser
import zlib
import hashlib
import sys

class GitRepository:
    def __init__(self, path, force=False):
        self.worktree = path
        self.gitdir = os.path.join(path, ".git")
        if not (force or os.path.isdir(self.gitdir)):
            raise Exception(f"Not a git repository: {path}")

def repo_path(repo, *path):
    return os.path.join(repo.gitdir, *path)

def repo_dir(repo, *path, mkdir=False):
    path = repo_path(repo, *path)
    if os.path.exists(path):
        if os.path.isdir(path):
            return path
        else:
            raise Exception(f"Not a directory: {path}")
    if mkdir:
        os.makedirs(path, exist_ok=True)
        return path
    return None

def repo_file(repo, *path, mkdir=False):
    if repo_dir(repo, *path[:-1], mkdir=mkdir):
        return repo_path(repo, *path)

def repo_create(path):
    repo = GitRepository(path, force=True)
    if os.path.exists(repo.worktree):
        if not os.path.isdir(repo.worktree):
            raise Exception(f"{path} is not a directory!")
        if os.path.exists(repo.gitdir) and os.listdir(repo.gitdir):
            raise Exception(f"{path} already contains a .git directory!")
    else:
        os.makedirs(repo.worktree, exist_ok=True)

    repo_dir(repo, "branches", mkdir=True)
    repo_dir(repo, "objects", mkdir=True)
    repo_dir(repo, "refs", "tags", mkdir=True)
    repo_dir(repo, "refs", "heads", mkdir=True)

    with open(repo_file(repo, "description"), "w") as f:
        f.write("Unnamed repository; edit this file 'description' to name the repository.\n")

    with open(repo_file(repo, "HEAD"), "w") as f:
        f.write("ref: refs/heads/main\n")  # Default branch (changed to 'main' for modern Git)

    with open(repo_file(repo, "config"), "w") as f:
        config = repo_default_config()
        config.write(f)

    return repo

def repo_default_config():
    ret = configparser.ConfigParser()
    ret.add_section("core")
    ret.set("core", "repositoryformatversion", "0")
    ret.set("core", "filemode", "false")  # Windows doesn't use file modes like Unix
    ret.set("core", "bare", "false")
    return ret

def repo_find(path=".", required=True):
    path = os.path.abspath(path)
    if os.path.isdir(os.path.join(path, ".git")):
        return GitRepository(path)

    parent = os.path.abspath(os.path.join(path, ".."))
    if parent == path:  # Reached root
        if required:
            raise Exception("No git directory.")
        else:
            return None
    return repo_find(parent, required)

class GitObject(object):
    def __init__(self, data=None):
        if data is not None:
            self.deserialize(data)
        else:
            self.init()

    def serialize(self):
        raise NotImplementedError("serialize not implemented")

    def deserialize(self, data):
        raise NotImplementedError("deserialize not implemented")

    def init(self):
        pass

class GitBlob(GitObject):
    fmt = b'blob'

    def serialize(self):
        return self.blobdata

    def deserialize(self, data):
        self.blobdata = data

def object_read(repo, sha):
    path = repo_file(repo, "objects", sha[0:2], sha[2:])
    if not os.path.isfile(path):
        raise Exception(f"No such sha: {sha}")

    with open(path, "rb") as f:
        raw = zlib.decompress(f.read())

    x = raw.find(b' ')
    fmt = raw[0:x]

    y = raw.find(b'\x00', x)
    size = int(raw[x:y].decode("ascii"))
    if size != len(raw) - y - 1:
        raise Exception("Malformed object")

    if fmt == b'blob':
        return GitBlob(raw[y+1:])
    else:
        raise Exception(f"Unknown type: {fmt.decode('ascii')}")

def object_write(obj, repo=None):
    data = obj.serialize()
    result = obj.fmt + b' ' + str(len(data)).encode() + b'\x00' + data
    sha = hashlib.sha1(result).hexdigest()

    if repo:
        path = repo_file(repo, "objects", sha[0:2], sha[2:], mkdir=True)
        if not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(zlib.compress(result))
    return sha

def object_find(repo, name, fmt=None, follow=True):
    return name  # Simple for now; expands later

def object_hash(fd, fmt, repo=None):
    data = fd.read()
    if fmt == b'blob':
        obj = GitBlob(data)
    else:
        raise Exception(f"Unknown type: {fmt}")
    return object_write(obj, repo)

def cmd_cat_file(args):
    repo = repo_find()
    obj = object_read(repo, object_find(repo, args.object, fmt=args.type.encode()))
    sys.stdout.buffer.write(obj.serialize())

def cmd_hash_object(args):
    if args.write:
        repo = repo_find()
    else:
        repo = None
    with open(args.path, "rb") as fd:
        sha = object_hash(fd, args.type.encode(), repo)
    print(sha)

def main():
    argparser = argparse.ArgumentParser(description="Simple Git clone for learning")
    argsubparsers = argparser.add_subparsers(title="Commands", dest="command")
    argsubparsers.required = True

    # init command
    argsp = argsubparsers.add_parser("init", help="Initialize a new, empty repo")
    argsp.add_argument("path", metavar="directory", nargs="?", default=".", help="Where to create the repo.")

    args = argparser.parse_args()

    if args.command == "init":
        repo_create(args.path)
        print(f"Initialized git directory at {os.path.abspath(args.path)}")
    elif args.command == "cat-file":
        cmd_cat_file(args)
    elif args.command == "hash-object":
        cmd_hash_object(args)
    else:
        raise RuntimeError(f"Unknown command: {args.command}")

if __name__ == "__main__":
    main()