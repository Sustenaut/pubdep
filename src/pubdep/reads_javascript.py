"""What a JavaScript or TypeScript file is able to do, by the names it reaches.

A name is followed to what it was declared as, in the scope that declares it,
through plain assignment and destructuring. `require` or `import` of anything
but a plain string, and `require`, `process` or the global object handed on
whole, are not followed: the file is marked unread.
"""

from __future__ import annotations

from tree_sitter import Node

from pubdep.syntax import MEANINGS, UNREAD, Code, Tree, begin, follow, line, same

# What importing a module gives, its own and its parts' (`fs/promises`).
_MODULES = {
    "programs": "child_process worker_threads cluster repl execa cross-spawn shelljs node-pty zx tinyexec bun",
    "network": """net http https http2 dgram tls dns undici axios got node-fetch ws request superagent needle ky
        cross-fetch isomorphic-fetch follow-redirects socket.io-client phin make-fetch-happen npm-registry-fetch
        _http_agent _http_client _http_common _http_incoming _http_outgoing _http_server _tls_common _tls_wrap""",
    "load code": "vm module inspector v8 jiti import-fresh require-from-string vm2 isolated-vm",
    "native": "ffi-napi koffi bindings node-gyp-build node-pre-gyp @mapbox/node-pre-gyp wasi node:sqlite",
    "files": "fs fs-extra graceful-fs",
}
_GIVEN = {name: ability for ability, names in _MODULES.items() for name in names.split()}
# What reaching a name gives; the longest entry a name starts with decides.
_NAMES = {
    "programs": "Deno Bun process.execve",
    "network": "fetch XMLHttpRequest WebSocket EventSource WebTransport RTCPeerConnection navigator.sendBeacon",
    "load code": """eval Function importScripts Worker SharedWorker process.binding process._linkedBinding
        process.mainModule process.getBuiltinModule require.cache require.extensions require.main.require
        module.require module.constructor module.children module.parent""",
    "native": "WebAssembly process.dlopen",
    "environment": "process.env",
    "": "Function.prototype Function.name Function.length",
}
_REACHED = {name: ability for ability, names in _NAMES.items() for name in names.split()}
_LEADS = {name.rsplit(".", cut)[0] for name in _REACHED for cut in range(name.count(".") + 1)}  # each, and what leads to it
_GLOBAL = {"globalThis", "global", "window", "self", "top", "parent", "frames"}
_WHOLE = {"require", "process", "global", "module"}  # handed on, they could be used for anything
_CONSTRUCTOR = "any constructor"  # of who knows what: a function's makes code from text
_TIMERS = {"setTimeout", "setInterval", "setImmediate", "execScript"}
_FUNCTIONS = {"function_declaration", "function_expression", "generator_function", "generator_function_declaration",
              "arrow_function", "method_definition"}
_OWN_THIS = _FUNCTIONS - {"arrow_function"}  # they have a `this` and `arguments` of their own
_SCOPES = _FUNCTIONS | {"program", "statement_block", "for_statement", "for_in_statement", "catch_clause",
                        "switch_body", "class", "class_declaration"}
_NAMED = {"identifier", "shorthand_property_identifier"}
_THROUGH = {"parenthesized_expression", "as_expression", "satisfies_expression", "non_null_expression",
            "await_expression"}
_EITHER = {"||", "&&", "??"}
_COMPARED = {"==", "===", "!=", "!==", "instanceof", "in"}


def read(data: bytes, language: str = "javascript") -> Code:
    code, tree = begin(language, data)
    if tree:
        follow(code, data, _Reader(code, tree).read)
    return code


class _Reader:
    def __init__(self, code: Code, tree: Tree) -> None:
        self.code, self.tree = code, tree
        self.scope: list[int] = []  # each node's scope, by the node that makes it
        self.outer: dict[int, int] = {}
        self.names: dict[int, dict[str, set[str]]] = {}  # what each declared name of a scope may stand for
        self.known: dict[int, set[str]] = {}  # what each expression may stand for, as far as the names are known
        self.declared: set[int] = set()  # the nodes that declare a name, and so reach nothing
        self.binding: list[tuple[Node, Node | None, set[str]]] = []  # pattern, value, and what a module gave

    def read(self) -> None:
        self._scopes()
        for node in self.tree.nodes:
            self._declare(node)
        for _ in range(3):  # an alias of an alias of an alias
            for pattern, value, given in self.binding:
                self._bind(pattern, given | self._paths(value))
        for node in self.tree.nodes:
            if node.type in _NAMED or node.type in ("member_expression", "subscript_expression"):
                self._reference(node)
            elif node.type in ("call_expression", "new_expression"):
                self._call(node)
            elif node.type in ("import_statement", "export_statement", "import_require_clause"):
                self._import(node)
            elif node.type == "string" and self._plain(node) == "constructor" and self.tree.parent(node).type in (
                    "variable_declarator", "assignment_expression"):
                self._unread(node, "constructor by its text")
            if node.type.endswith("identifier") and b"\\" in self.tree.data[node.start_byte:node.end_byte]:
                self._unread(node, "a name written in escapes")

    # Declaring

    def _scopes(self) -> None:
        for at, node in enumerate(self.tree.nodes):
            above = self.tree.up[at]
            outer = self.scope[above] if above >= 0 else at
            if node.type in _SCOPES or above < 0:
                self.scope.append(at)
                self.outer[at] = outer
                self.names[at] = {}
            else:
                self.scope.append(outer)

    def _of(self, node: Node) -> int:
        return self.scope[self.tree.at[node.id]]

    def _function(self, scope: int) -> int:
        """The nearest scope a `var` belongs to."""
        while self.tree.nodes[scope].type not in _FUNCTIONS and self.outer[scope] != scope:
            scope = self.outer[scope]
        return scope

    def _declare(self, node: Node) -> None:
        kind = node.type
        if kind == "variable_declarator":
            above = self.tree.parent(node)
            here = self._of(node)
            var = above.type == "variable_declaration"
            self._names(node.child_by_field_name("name"), self._function(here) if var else here)
            if var and self._function(here) == 0:  # what node gives a file stays until something else is assigned
                for name in _bound(node.child_by_field_name("name")):
                    text = self.tree.text(name)
                    if text == "require" or (text == "module" and node.child_by_field_name("value") is None):
                        self.names[0][text].add(text)
            self.binding.append((node.child_by_field_name("name"), node.child_by_field_name("value"), set()))
        elif kind in _FUNCTIONS or kind in ("class", "class_declaration"):
            name = node.child_by_field_name("name")
            own = self._of(node)
            if name is not None and name.type in ("identifier", "type_identifier"):
                self._names(name, self.outer[own] if kind.endswith("declaration") else own)
            self._parameters(node, own)
        elif kind == "catch_clause" and node.child_by_field_name("parameter") is not None:
            self._names(node.child_by_field_name("parameter"), self._of(node))
        elif kind == "for_in_statement" and node.child_by_field_name("kind") is not None:
            self._names(node.child_by_field_name("left"), self._of(node))
        elif kind == "assignment_expression" and node.child_by_field_name("left").type in ("identifier", "object_pattern"):
            self.binding.append((node.child_by_field_name("left"), node.child_by_field_name("right"), set()))
            if node.child_by_field_name("left").type == "identifier":
                self.declared.add(node.child_by_field_name("left").id)
        elif kind == "import_statement":
            self._imported_names(node)

    def _parameters(self, node: Node, own: int) -> None:
        single = node.child_by_field_name("parameter")
        listed = node.child_by_field_name("parameters")
        parameters = [single] if single is not None else _written(listed) if listed is not None else []
        given = self._given_at_once(node)
        for at, parameter in enumerate(parameters):
            pattern = parameter.child_by_field_name("pattern") if parameter.type.endswith("_parameter") else parameter
            if pattern is None:
                continue
            self._names(pattern, own)
            if at < len(given):
                self.binding.append((pattern, given[at], set()))

    def _given_at_once(self, function: Node) -> list[Node]:
        """What a function called where it is written is called with."""
        node = function
        above = self.tree.parent(node)
        while above is not None and above.type == "parenthesized_expression":
            node, above = above, self.tree.parent(above)
        if above is None or above.type != "call_expression" or not same(above.child_by_field_name("function"), node):
            return []
        return _arguments(above)

    def _names(self, pattern: Node | None, scope: int) -> None:
        """Declares each name of a pattern in a scope."""
        for node in _bound(pattern):
            self.declared.add(node.id)
            self.names[scope].setdefault(self.tree.text(node), set())

    def _imported_names(self, node: Node) -> None:
        source = self._plain(node.child_by_field_name("source"))
        whole = {"process"} if source is not None and _module(source) == "process" else set()
        for child in (one for clause in node.named_children if clause.type == "import_clause" for one in _written(clause)):
            if child.type == "named_imports":
                for one in _written(child):
                    name = one.child_by_field_name("name")
                    alias = one.child_by_field_name("alias") or name
                    self._names(alias, self._of(node))
                    given = whole  # `default as x`: the module itself
                    if name is not None:
                        self.declared.add(name.id)
                    if name is not None and self.tree.text(name) != "default":
                        given = {f"{path}.{self.tree.text(name)}" for path in whole}
                    self.binding.append((alias, None, given))
            else:
                target = child.named_children[0] if child.type == "namespace_import" else child
                self._names(target, self._of(node))
                self.binding.append((target, None, whole))

    def _bind(self, pattern: Node | None, paths: set[str]) -> None:
        """What each name of a pattern may stand for, when the pattern takes one of `paths`."""
        if pattern is None or not (paths or pattern.type == "object_pattern"):
            return
        if pattern.type in ("identifier", "shorthand_property_identifier_pattern"):
            found = self._lookup(self.tree.text(pattern), self._of(pattern))
            if found is None:  # a global nobody declared
                found = self.names[0].setdefault(self.tree.text(pattern), set())
            if len(found | paths) > MEANINGS:
                self._unread(pattern, "a name that stands for too much")
                return
            if not paths <= found:
                found |= paths
                self.known.clear()
            for path in paths:
                self._mention(path, pattern)
        elif pattern.type == "object_pattern":
            for child in _written(pattern):
                self._bind_part(child, paths)
        elif pattern.type in ("assignment_pattern", "object_assignment_pattern"):
            self._bind(pattern.child_by_field_name("left"), paths)
        elif paths & _WHOLE:
            self._unread(pattern, f"{min(paths & _WHOLE)} taken apart")

    def _bind_part(self, child: Node, paths: set[str]) -> None:
        if child.type == "rest_pattern":
            self._bind(child.named_children[0], paths)
            return
        named = child.child_by_field_name("left") if child.type == "object_assignment_pattern" else child
        key = named.child_by_field_name("key") if named.type == "pair_pattern" else named
        name = self._plain(key) if key.type == "string" else None if key.type == "computed_property_name" else self.tree.text(key)
        if name is None:
            if paths & _WHOLE:
                self._unread(child, f"{min(paths & _WHOLE)} with a name made at run time")
            return
        self._bind(named.child_by_field_name("value") if named.type == "pair_pattern" else named,
                   {"Function"} if name == "constructor" else _known(paths, name))

    # Following

    def _lookup(self, name: str, scope: int) -> set[str] | None:
        while True:
            self.tree.step()
            if name in self.names[scope]:
                return self.names[scope][name]
            if self.outer[scope] == scope:
                return None
            scope = self.outer[scope]

    def _paths(self, node: Node | None) -> set[str]:
        """What an expression may stand for: the names it leads to."""
        if node is None:
            return set()
        if node.id not in self.known:
            self.tree.step()
            self.known[node.id] = self._led_to(node)
        return self.known[node.id]

    def _led_to(self, node: Node) -> set[str]:
        kind = node.type
        if kind in _NAMED:
            name = self.tree.text(node)
            found = self._lookup(name, self._of(node))
            return {_rooted(name)} if found is None else set(found)
        if kind == "member_expression":
            name = self.tree.text(node.child_by_field_name("property"))
            return self._parts(node, name)
        if kind == "subscript_expression":
            plain = self._plain(node.child_by_field_name("index"))
            return set() if plain is None else self._parts(node, plain)
        if kind in _THROUGH:
            return self._paths(_written(node)[0])
        if kind == "ternary_expression":
            return self._paths(node.child_by_field_name("consequence")) | self._paths(node.child_by_field_name("alternative"))
        if kind == "binary_expression" and _operator(node) in _EITHER:
            return self._paths(node.child_by_field_name("left")) | self._paths(node.child_by_field_name("right"))
        if kind == "assignment_expression":
            return self._paths(node.child_by_field_name("right"))
        if kind == "sequence_expression":
            return self._paths(_written(node)[-1])
        return self._called(node) if kind == "call_expression" else set()

    def _parts(self, node: Node, name: str) -> set[str]:
        """What `object.name` may stand for, as far as it matters to know."""
        whose = node.child_by_field_name("object")
        found = _known(self._paths(whose), name)
        if name == "constructor" and not found:
            return {"Function" if _bare(whose).type in _FUNCTIONS else _CONSTRUCTOR}
        return found

    def _called(self, node: Node) -> set[str]:
        """What `require("process")` gives, `require.bind(null)`, or `(function () { return this })()`."""
        function = node.child_by_field_name("function")
        loaded = self._loaded(node)
        if loaded:
            plain = self._plain(loaded[0])
            return {"process"} if plain is not None and _module(plain) == "process" else set()
        written = _bare(function)
        if written.type == "function_expression" and any(
                one.type == "return_statement" and any(_bare(what).type == "this" for what in one.named_children)
                for one in written.child_by_field_name("body").named_children):
            return {"global"}
        if function.type == "member_expression" and self.tree.text(function.child_by_field_name("property")) == "bind":
            return self._paths(function.child_by_field_name("object"))
        return set()

    def _loads(self, function: Node) -> bool:
        return function.type == "import" or "require" in self._paths(function)

    def _loaded(self, call: Node) -> list[Node | None]:
        """What a call loads, in a list: nothing if it loads no module, None if it can't be told."""
        function = call.child_by_field_name("function")
        given = _arguments(call)
        if self._loads(function):
            return [given[0] if given else None]
        way = self._last(function)
        if way not in ("call", "apply") or not self._loads(function.child_by_field_name("object")):
            return []
        if way == "apply":
            given = [None, *(_written(given[1]) if len(given) > 1 and given[1].type == "array" else [])]
        return [given[1] if len(given) > 1 else None]

    def _plain(self, node: Node | None) -> str | None:
        """The text of a string written plainly, with nothing in it to work out."""
        if node is None or node.type not in ("string", "template_string"):
            return None
        text = self.tree.text(node)
        if "\\" in text or any(child.type == "template_substitution" for child in node.named_children):
            return None
        return text[1:-1]

    def _pieced(self, node: Node) -> bool:
        """Whether a name is put together from written pieces, which only hides it."""
        if node.type in ("string", "template_string"):
            return self._plain(node) is None and not any(c.type == "template_substitution" for c in node.named_children)
        if node.type == "parenthesized_expression":
            return self._pieced(_written(node)[0])
        if node.type == "binary_expression":
            sides = [node.child_by_field_name("left"), node.child_by_field_name("right")]
            return all(side.type in ("string", "template_string") or self._pieced(side) for side in sides)
        if node.type == "call_expression":
            return self.tree.text(node.child_by_field_name("function")).endswith(("fromCharCode", "atob", "Buffer.from"))
        return False

    # Finding

    def _unread(self, node: Node, what: str) -> None:
        self.code.able(UNREAD, what, line(node))

    def _mention(self, path: str, node: Node) -> None:
        parts = path.split(".")
        for length in range(len(parts), 0, -1):
            ability = _REACHED.get(".".join(parts[:length]))
            if ability is not None:
                if ability:
                    self.code.able(ability, path, line(node))
                return

    def _reference(self, node: Node) -> None:
        if node.id in self.declared or self._asked(node):
            return
        if self.tree.text(node) == "arguments" and self._lookup("arguments", self._of(node)) is None and not any(
                above.type in _OWN_THIS for above in self.tree.above(node)):
            self._unread(node, "all that node gives a file")
        for path in self._paths(node):
            self._mention(path, node)
            if path in _WHOLE and self._handed_on(node):
                self._unread(node, f"{path} handed on")
        if node.type == "subscript_expression":
            index = node.child_by_field_name("index")
            whose = node.child_by_field_name("object")
            whole = self._paths(whose) & _WHOLE or _bare(whose).type in _FUNCTIONS
            if self._pieced(index) or (whole and self._plain(index) is None):
                self._unread(node, "a name made at run time")
        name = self._last(node)
        inside = node.child_by_field_name("object") if name == "constructor" else None
        if inside is not None and self._last(inside) == "constructor":
            self.code.able("load code", "constructor.constructor", line(node))

    def _last(self, node: Node) -> str | None:
        if node.type == "member_expression":
            return self.tree.text(node.child_by_field_name("property"))
        return self._plain(node.child_by_field_name("index")) if node.type == "subscript_expression" else None

    def _asked(self, node: Node) -> bool:
        """Whether a name is only asked about: `typeof fetch`, `x instanceof Function`."""
        above = self.tree.parent(node)
        if above is None or above.type in ("type_query", "nested_identifier", "nested_type_identifier"):
            return True
        if above.type in ("export_specifier", "namespace_export"):
            return any(one.type == "export_statement" and one.child_by_field_name("source") is not None
                       for one in self.tree.above(node))
        return (above.type == "unary_expression" and _operator(above) == "typeof") or (
            above.type == "binary_expression" and _operator(above) in _COMPARED)

    def _handed_on(self, node: Node) -> bool:
        """Whether the whole of `require` or the like goes where it isn't followed."""
        for above in self.tree.above(node):
            kind = above.type
            if kind in _THROUGH or kind == "sequence_expression" or (
                    kind == "binary_expression" and _operator(above) in _EITHER) or (
                    kind == "ternary_expression" and not same(above.child_by_field_name("condition"), node)):
                node = above
                continue
            if kind in ("member_expression", "subscript_expression"):
                return not same(above.child_by_field_name("object"), node)
            if kind == "variable_declarator":
                return any(one.type == "export_statement" for one in list(self.tree.above(above))[:2])
            if kind == "assignment_expression":
                return same(above.child_by_field_name("right"), node) and above.child_by_field_name("left").type not in (
                    "identifier", "object_pattern")
            if kind == "arguments":
                return not self._followed_in(above, node)
            return kind not in ("expression_statement", "ternary_expression", "unary_expression", "binary_expression",
                                "if_statement", "while_statement", "call_expression", "new_expression")
        return True

    def _followed_in(self, arguments: Node, node: Node) -> bool:
        """Whether an argument goes to a parameter of a function written right there."""
        function = self.tree.parent(arguments).child_by_field_name("function")
        while function is not None and function.type == "parenthesized_expression":
            function = _written(function)[0]
        if function is None or function.type not in _FUNCTIONS:
            return False
        listed = function.child_by_field_name("parameters")
        self.tree.step(arguments.child_count)  # they are listed again for each of them
        at = [one.id for one in _written(arguments)].index(node.id)
        return function.child_by_field_name("parameter") is not None or (
            listed is not None and at < len(_written(listed)) and "arguments" not in self.tree.text(function))

    def _call(self, node: Node) -> None:
        function = node.child_by_field_name("function") or node.child_by_field_name("constructor")
        given = _arguments(node)
        loaded = self._loaded(node) if node.type == "call_expression" else []
        if loaded:
            plain = self._plain(loaded[0])
            if plain is None:
                self._unread(node, "a module named at run time")
            else:
                self._module(plain, node)
        elif node.type == "call_expression" and _CONSTRUCTOR in self._paths(
                function.child_by_field_name("object") if self._last(function) in ("call", "apply") else function):
            self.code.able("load code", "a constructor called as a function", line(node))
        elif given and self._paths(function) & _TIMERS and given[0].type in ("string", "template_string", "binary_expression"):
            self.code.able("load code", "a timer given text", line(node))

    def _import(self, node: Node) -> None:
        words = [child.type for child in node.children[:3]]
        if "type" in words or "typeof" in words:
            return
        named = [one for clause in node.named_children for one in ([clause] if clause.type == "named_imports" else clause.named_children)
                 if one.type == "named_imports"]
        ones = [one for names in named for one in _written(names)]
        if ones and all(one.children[0].type == "type" for one in ones):
            return
        source = node.child_by_field_name("source")
        if source is not None:
            plain = self._plain(source)
            if plain is None:
                self._unread(node, "a module named in escapes")
            else:
                self._module(plain, node)

    def _module(self, name: str, node: Node) -> None:
        styles = name.endswith(".css")
        if styles and (node.type != "call_expression" or node.child_by_field_name("function").type == "import"):
            return  # node refuses these, so only a bundler takes them
        self.code.loads.append(name)
        if name.startswith("."):
            return
        if styles:
            self._unread(node, f"{name} as code")
        if name.startswith(("http:", "https:", "data:", "blob:", "file:", "/")):
            self.code.able("load code", f"a module from {name}", line(node))
            return
        ability = _GIVEN.get(name) or _GIVEN.get(_module(name)) or _GIVEN.get(_module(name).split("/")[0])
        if ability:
            self.code.able(ability, name, line(node))


def _module(name: str) -> str:
    return name.removeprefix("node:")


def _rooted(path: str) -> str:
    """The path without the global object it may start at: `window.fetch` is `fetch`."""
    first, _, rest = path.partition(".")
    while first in _GLOBAL:
        if not rest:
            return "global"
        first, _, rest = rest.partition(".")
    return f"{first}.{rest}" if rest else first


def _known(paths: set[str], name: str) -> set[str]:
    """What `name` is, of what each path leads to, as far as it matters to know."""
    if name == "default":  # a module taken whole, by another way
        return paths & _WHOLE
    found = {_rooted(f"{path}.{name}") for path in paths}
    return {path for path in found if path in _LEADS or path in _WHOLE or path.rsplit(".", 1)[0] in _REACHED}


def _bare(node: Node) -> Node:
    """The expression without the parentheses around it."""
    while node.type == "parenthesized_expression":
        node = _written(node)[0]
    return node


def _operator(node: Node) -> str:
    return node.child_by_field_name("operator").type


def _written(node: Node) -> list[Node]:
    return [child for child in node.named_children if child.type != "comment"]


def _arguments(call: Node) -> list[Node]:
    given = call.child_by_field_name("arguments")
    return _written(given) if given is not None and given.type == "arguments" else []


def _bound(pattern: Node | None) -> list[Node]:
    """The nodes of a pattern that each declare a name."""
    if pattern is None:
        return []
    if pattern.type in ("identifier", "type_identifier", "shorthand_property_identifier_pattern"):
        return [pattern]
    if pattern.type == "pair_pattern":
        return _bound(pattern.child_by_field_name("value"))
    if pattern.type in ("assignment_pattern", "object_assignment_pattern"):
        return _bound(pattern.child_by_field_name("left"))
    if pattern.type in ("object_pattern", "array_pattern", "rest_pattern"):
        return [node for child in pattern.named_children for node in _bound(child)]
    return []
