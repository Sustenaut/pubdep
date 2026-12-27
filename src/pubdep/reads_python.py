"""What a Python file is able to do, by the names it reaches.

Every name is followed to the module it came from, through `import … as`,
`from … import` and plain assignment. A name worked out at run time is not
followed: the file is marked unread. A local variable never hides a built-in
here, so `eval` counts wherever it is written.
"""

from __future__ import annotations

import re
import unicodedata

from tree_sitter import Node

from pubdep.syntax import MEANINGS, UNREAD, Code, Tree, begin, follow, line, same

# What reaching a name gives; the longest entry a name starts with decides.
_GIVES = {
    "programs": """subprocess pty multiprocessing _posixsubprocess webbrowser os.system os.popen os.fork os.forkpty
        os.startfile os.execl os.execle os.execlp os.execlpe os.execv os.execve os.execvp os.execvpe os.spawnl
        os.spawnle os.spawnlp os.spawnlpe os.spawnv os.spawnve os.spawnvp os.spawnvpe os.posix_spawn os.posix_spawnp
        asyncio.create_subprocess_exec asyncio.create_subprocess_shell asyncio.subprocess
        antigravity mailcap distutils.spawn setuptools._distutils.spawn _winapi
        sh plumbum pexpect invoke fabric""",
    "network": """socket _socket ssl _ssl socketserver http.client http.server urllib.request ftplib smtplib poplib
        imaplib telnetlib nntplib xmlrpc asyncio.open_connection asyncio.start_server asyncio.open_unix_connection
        asyncio.start_unix_server requests httpx httpcore aiohttp urllib3 websockets websocket pycurl paramiko
        grpc h11 h2 trio anyio tornado twisted zmq dns""",
    "load code": """importlib imp runpy code codeop pickle _pickle cPickle marshal shelve dill cloudpickle jsonpickle
        zipimport builtins.eval builtins.exec builtins.compile builtins.__import__ sys.path_hooks sys.meta_path
        sys.setprofile sys.settrace sys._getframe sys._current_frames pydoc timeit cProfile profile pdb bdb trace doctest
        pkgutil.resolve_name site.main site.addsitedir site.addpackage site.execsitecustomize site.execusercustomize
        distutils.core.run_setup _imp _frozen_importlib _frozen_importlib_external types.FunctionType types.LambdaType
        types.CodeType yaml.unsafe_load gc.get_objects gc.get_referrers gc.get_referents logging.config test.support pip ensurepip""",
    "native": "ctypes _ctypes cffi _cffi_backend",
    "files": """shutil tempfile io.open _io.open builtins.open os.open os.write os.remove os.unlink os.rename os.replace os.chmod
        os.chown os.link os.symlink os.mkdir os.makedirs os.rmdir os.removedirs os.truncate""",
    "environment": "os.environ os.environb os.getenv os.getenvb os.putenv",
    "": "importlib.metadata importlib.resources importlib.abc importlib.util.find_spec",  # harmless parts of the above
}
_GIVEN = {name: ability for ability, names in _GIVES.items() for name in names.split()}
# Modules of which only some names matter. Handed on whole, they could be used for any.
_PARTLY = {"os", "sys", "builtins", "asyncio", "http", "urllib"}
_SAME = {"posix": "os", "nt": "os", "__builtins__": "builtins", "__builtin__": "builtins"}
# Modules that are what they are, whichever module they are reached through.
_ROOTS = {"os", "sys", "subprocess", "socket", "builtins", "importlib", "ctypes", "pickle", "marshal", "runpy", "pty",
          "multiprocessing", "asyncio", "zipimport", "pydoc", "timeit", "posix", "nt"}
_KINDS = {"types.FunctionType", "types.LambdaType", "types.CodeType"}  # mostly asked about, as in isinstance
# An event loop's ways out, whatever the loop is called.
_LOOPS = {"subprocess_exec": "programs", "subprocess_shell": "programs", "create_connection": "network",
          "create_server": "network", "create_unix_connection": "network", "create_unix_server": "network",
          "create_datagram_endpoint": "network", "sock_connect": "network"}
_ALL = "globals()"  # every name of the file, as a table
_TABLES = {"__dict__", "__getattribute__"}  # a module's names, to be asked for by a text
_BUILTINS = {"eval", "exec", "compile", "__import__", "open"}
# Attributes that lead from any object to every other.
_INSIDE = {"__subclasses__", "__globals__", "__builtins__", "__loader__", "f_globals", "f_locals", "f_builtins",
           "__code__"}
_DEEP = 12  # dots in a name; one longer is made by a loop, not by a person
_ALL_NAMES = {"globals", "locals", "vars"}
_COOKIE = re.compile(rb"^[ \t\f]*#.*?coding[:=][ \t]*([-\w.]+)")
_PLAIN_CODES = {"utf-8", "utf8", "ascii", "us-ascii", "utf-8-unix"}
_THROUGH = {"parenthesized_expression", "conditional_expression", "boolean_operator", "named_expression"}


def read(data: bytes) -> Code:
    code, tree = begin("python", data)
    for first in data.split(b"\n", 2)[:2]:
        cookie = _COOKIE.match(first)
        if cookie and cookie[1].decode().lower().replace("_", "-") not in _PLAIN_CODES:
            code.not_whole(data, f"written in the encoding {cookie[1].decode()}")
    if tree:
        follow(code, data, _Reader(code, tree).read)
    return code


class _Reader:
    def __init__(self, code: Code, tree: Tree) -> None:
        self.code, self.tree = code, tree
        self.names: dict[str, set[str]] = {}  # what each name of the file may stand for
        self.known: dict[int, set[str]] = {}  # what each expression may stand for, as far as the names are known

    def read(self) -> None:
        for node in self.tree.nodes:
            if node.type == "import_statement":
                self._import(node)
            elif node.type == "import_from_statement":
                self._from(node)
        assigned = [node for node in self.tree.nodes if node.type in ("assignment", "named_expression")]
        for _ in range(3):  # an alias of an alias of an alias
            for node in assigned:
                self._assign(node)
        for node in self.tree.nodes:
            if node.type in ("identifier", "attribute"):
                self._reference(node)
            elif node.type == "call":
                self._call(node)
            elif node.type == "subscript":
                self._subscript(node)
            elif node.type == "string" and self._plain(node) in _INSIDE:
                self._unread(node, f"{self._plain(node)} by its text")

    def _name(self, node: Node) -> str:
        return unicodedata.normalize("NFKC", "".join(self.tree.text(node).split()))  # as Python reads it

    # Binding

    def _bind(self, name: str, path: str, node: Node) -> None:
        found = self.names.setdefault(name, set())
        if len(found) >= MEANINGS or path.count(".") > _DEEP:
            self._unread(node, "a name that stands for too much")
            return
        if path not in found:
            found.add(path)
            self.known.clear()
        if path in _PARTLY and name.strip("_") != path:  # another file may take it by this name
            self._unread(node, f"{path} under the name {name}")

    def _import(self, node: Node) -> None:
        for one in node.children_by_field_name("name"):
            if one.type == "aliased_import":
                path = _rooted(self._name(one.child_by_field_name("name")))
                self._bind(self._name(one.child_by_field_name("alias")), path, one)
            else:
                path = _rooted(self._name(one))
                self._bind(path.split(".")[0], path.split(".")[0], one)
            self._mention(path, one)

    def _from(self, node: Node) -> None:
        source = node.child_by_field_name("module_name")
        module = self._name(source)
        if module == "__future__":
            return
        if any(child.type == "wildcard_import" for child in node.children):
            self._mention(_rooted(module), node)
            if _rooted(module) in _PARTLY:
                self._unread(node, f"everything in {module}")
            return
        for one in node.children_by_field_name("name"):
            named = one.child_by_field_name("name") if one.type == "aliased_import" else one
            name = self._name(named)
            path = _rooted(f"{module}.{name}")
            self._bind(self._name(one.child_by_field_name("alias")) if one.type == "aliased_import" else name, path, one)
            self._mention(path, one)

    def _assign(self, node: Node) -> None:
        left, right = (node.child_by_field_name(field) for field in
                       (("left", "right") if node.type == "assignment" else ("name", "value")))
        if left is not None and right is not None and left.type == "identifier":
            for path in self._paths(right):
                self._bind(self._name(left), path, node)

    # Following

    def _paths(self, node: Node | None) -> set[str]:
        """What an expression may stand for: the dotted names it leads to."""
        if node is None:
            return set()
        if node.id not in self.known:
            self.tree.step()
            self.known[node.id] = self._led_to(node)
        return self.known[node.id]

    def _led_to(self, node: Node) -> set[str]:
        if node.type == "identifier":
            name = self._name(node)
            found = set(self.names.get(name, ()))
            if name in _BUILTINS:
                found.add(f"builtins.{name}")
            elif name in _SAME:
                found.add(_SAME[name])
            return found
        if node.type == "attribute":
            name = self._name(node.child_by_field_name("attribute"))
            return {_rooted(f"{path}.{name}") for path in self._paths(node.child_by_field_name("object"))}
        if node.type == "named_expression":
            return self._paths(node.child_by_field_name("value"))
        if node.type in _THROUGH:
            return {path for child in node.named_children for path in self._paths(child)}
        if node.type == "call":
            return self._called(node)
        if node.type == "subscript":
            plain = self._plain(node.child_by_field_name("subscript"))
            value = node.child_by_field_name("value")
            if plain and "sys.modules" in self._paths(value):
                return {_rooted(plain)}
            if plain == "__builtins__" and _ALL in self._paths(value):
                return {"builtins"}
        return set()

    def _called(self, node: Node) -> set[str]:
        """The module `__import__("os")` gives, or the name `getattr(os, "system")` does."""
        given = _positional(node)
        if self._is(node, "globals"):
            return {_ALL}
        if given and self._imports(node):
            plain = self._plain(given[0])
            return {_rooted(plain)} if plain else set()
        if len(given) > 1 and self._is(node, "getattr"):
            plain = self._plain(given[1])
            return {_rooted(f"{path}.{plain}") for path in self._paths(given[0])} if plain else set()
        return set()

    def _imports(self, call: Node) -> bool:
        paths = self._paths(call.child_by_field_name("function"))
        return bool(paths & {"builtins.__import__", "importlib.import_module", "importlib.__import__"})

    def _is(self, call: Node, name: str) -> bool:
        function = call.child_by_field_name("function")
        return function.type == "identifier" and self._name(function) == name

    def _plain(self, node: Node | None) -> str | None:
        """The text of a string written plainly: in one piece, with nothing in it to work out."""
        if node is None or node.type != "string":
            return None
        pieces = [child for child in node.children if child.type not in ("string_start", "string_end")]
        if any(child.type != "string_content" for child in pieces) or b"\\" in self.tree.data[node.start_byte:node.end_byte]:
            return None
        return "".join(self.tree.text(child) for child in pieces)

    def _pieced(self, node: Node | None) -> bool:
        """Whether a string is put together from written pieces, which only hides it."""
        if node is None:
            return False
        if node.type == "string":
            return self._plain(node) is None and b"{" not in self.tree.data[node.start_byte:node.end_byte]
        if node.type == "concatenated_string":
            return True
        return node.type == "binary_operator" and all(
            child.type == "string" or self._pieced(child) for child in node.named_children)

    # Finding

    def _unread(self, node: Node, what: str) -> None:
        self.code.able(UNREAD, what, line(node))

    def _mention(self, path: str, node: Node) -> None:
        ability = _ability(path)
        if ability and not (path in _KINDS and self._asked(node)):
            self.code.able(ability, path, line(node))

    def _asked(self, node: Node) -> bool:
        """Whether a type is only asked about or named: in `isinstance`, a comparison, an annotation or an import."""
        if node.type in ("dotted_name", "aliased_import", "import_from_statement"):
            return True
        for above in self.tree.above(node):
            if above.type in ("comparison_operator", "type"):
                return True
            if above.type == "call":
                return any(self._is(above, name) for name in ("isinstance", "issubclass"))
        return False

    def _own(self, node: Node) -> bool:
        """Whether a name is a parameter or a variable of the function it is in."""
        name = self._name(node)
        for above in self.tree.above(node):
            if above.type in ("function_definition", "lambda"):
                listed = above.child_by_field_name("parameters")
                self.tree.step(listed.child_count if listed is not None else 0)  # they are listed again for each name
                if listed is not None and any(self._name(one) == name for one in _parameters(listed)):
                    return True
        return False

    def _reference(self, node: Node) -> None:
        above = self.tree.parent(node)
        if above is None or self._only_names(node, above):
            return
        if node.type == "attribute":
            name = self._name(node.child_by_field_name("attribute"))
            if name in _INSIDE:
                self._unread(node, f".{name}")
            if name in _LOOPS:
                self.code.able(_LOOPS[name], f".{name}", line(node))
            if name in _TABLES and self._paths(node.child_by_field_name("object")) & _PARTLY:
                self._unread(node, "a module's names as a table")
        elif self._name(node) == "globals" and not (
                above.type == "call" and same(above.child_by_field_name("function"), node)) and not self._own(node):
            self._unread(node, "globals handed on")
        for path in self._paths(node):
            self._mention(path, node)
            if path in _PARTLY and self._handed_on(node):
                self._unread(node, f"{path} handed on")
            elif path == "sys.modules" and not (above.type == "subscript" and same(above.child_by_field_name("value"), node)):
                self._unread(node, path)

    def _only_names(self, node: Node, above: Node) -> bool:
        """Whether the node is a word that reaches nothing: an attribute's own
        name, an import's, a keyword argument's or a parameter's."""
        if above.type == "attribute":
            return same(above.child_by_field_name("attribute"), node)
        if above.type in ("keyword_argument", "default_parameter", "typed_default_parameter"):
            return same(above.child_by_field_name("name"), node)
        return above.type in ("dotted_name", "aliased_import", "parameters", "lambda_parameters", "typed_parameter",
                              "global_statement", "nonlocal_statement", "delete_statement") or (
            above.type in ("function_definition", "class_definition") and same(above.child_by_field_name("name"), node)) or (
            above.type == "assignment" and same(above.child_by_field_name("left"), node))

    def _handed_on(self, node: Node) -> bool:
        """Whether a module goes where it isn't followed: anywhere but `os.name`,
        `x = os`, `getattr(os, …)` and a comparison."""
        for above in self.tree.above(node):
            if above.type in _THROUGH:
                node = above
                continue
            if above.type == "attribute" or above.type == "comparison_operator":
                return False
            if above.type == "assignment":
                return above.child_by_field_name("left").type != "identifier"
            if above.type == "argument_list":
                call = self.tree.parent(above)
                asked = call.type == "call" and any(self._is(call, name) for name in ("getattr", "hasattr"))
                return not (asked and same(above.named_child(0), node))
            return above.type != "expression_statement"
        return True

    def _call(self, node: Node) -> None:
        given = _positional(node)
        function = node.child_by_field_name("function")
        if self._imports(node):
            plain = self._plain(given[0]) if given else None
            if plain is None:
                self._unread(node, "a module named at run time")
            else:
                self._mention(_rooted(plain), node)
        elif self._is(node, "getattr") and len(given) > 1:
            if self._plain(given[1]) is None and (self._paths(given[0]) or self._pieced(given[1])):
                self._unread(node, "getattr with a name made at run time")
            for path in self._called(node):
                self._mention(path, node)
        elif function.type == "identifier" and self._name(function) in _ALL_NAMES:
            above = self.tree.parent(node)
            if given and any(path in _PARTLY for path in self._paths(given[0])):
                self._unread(node, "a module's names as a table")
            elif above is not None and above.type == "subscript" and same(above.child_by_field_name("value"), node) \
                    and self._plain(above.child_by_field_name("subscript")) is None:
                self._unread(node, f"{self._name(function)}() with a name made at run time")

    def _subscript(self, node: Node) -> None:
        key = node.child_by_field_name("subscript")
        paths = self._paths(node.child_by_field_name("value"))
        if self._pieced(key) or (_ALL in paths and self._plain(key) is None):
            self._unread(node, "a name made at run time")
        if "sys.modules" not in paths:
            return
        plain = self._plain(key)
        if plain is not None:
            self._mention(_rooted(plain), node)
        elif self.tree.text(key) != "__name__":
            self._unread(node, "sys.modules with a name made at run time")


def _positional(call: Node) -> list[Node]:
    arguments = call.child_by_field_name("arguments")
    if arguments is None or arguments.type != "argument_list":
        return []
    return [child for child in arguments.named_children if child.type not in ("keyword_argument", "comment")]


def _parameters(listed: Node) -> list[Node]:
    """The names a function takes."""
    found = []
    for one in listed.named_children:
        while one is not None and one.type != "identifier":
            one = one.child_by_field_name("name") or next(iter(one.named_children), None)
        found += [one] if one is not None else []
    return found


def _rooted(path: str) -> str:
    """The path from the last module in it that has a name of its own: another
    module's `os` is os, so `shutil.os.system` is `os.system`."""
    parts = path.split(".")
    for at in range(len(parts) - 1, 0, -1):
        if parts[at].strip("_") in _ROOTS:
            parts = [parts[at].strip("_"), *parts[at + 1:]]
            break
    parts[0] = _SAME.get(parts[0], parts[0])
    return ".".join(parts)


def _ability(path: str) -> str:
    parts = path.split(".")
    for length in range(len(parts), 0, -1):
        known = _GIVEN.get(".".join(parts[:length]))
        if known is not None:
            return known
    return ""
