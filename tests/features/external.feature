Feature: What a third-party release gained
  Before a new release of someone else's package is taken, its files are read
  and held against the version we have. A file that can now start programs,
  reach the network or load code is named, and so is anything that runs by
  itself. What can't be read counts as something it could do.

  @rule:reads_python.names
  Rule: A Python name is followed to what it means, and one made at run time is unread

    Scenario Outline: Python: <code>
      When I read the "python" file `<code>`
      Then it is able to: <abilities>

      Examples: Found
        | code                                                       | abilities         |
        | from os import system; system('x')                         | programs          |
        | import os as o; o.system('x')                              | programs, unread  |
        | import asyncio; asyncio.create_subprocess_shell('x')       | programs          |
        | import builtins; builtins.exec('x')                        | load code         |
        | import shutil; shutil.os.system('x')                       | files, programs   |
        | import sys; sys.modules['os'].system('x')                  | programs          |
        | from .compat import os; os.system('x')                     | programs          |
        | import os; run = getattr(os, 'system'); run('x')           | programs          |
        | __import__('subprocess').run('x')                          | load code, programs |
        | ｅｘｅｃ('x')                                               | load code         |
        | import requests                                            | network           |
        | import httpx                                               | network           |
        | import http.client                                         | network           |
        | import ctypes                                              | native            |
        | import inspect; inspect.importlib.import_module('os')      | load code         |
        | import pydoc; pydoc.pipepager('', 'x')                     | load code         |
        | import timeit; timeit.timeit('x')                          | load code         |
        | import pkgutil; pkgutil.resolve_name('os:system')('x')     | load code         |
        | import types; types.FunctionType(code, {})()               | load code         |
        | import types; make = types.CodeType; make()                | load code         |
        | import gc; gc.get_objects()                                | load code         |
        | import sys; sys._getframe(1)                               | load code         |
        | import logging.config                                      | load code         |
        | import _frozen_importlib                                   | load code         |
        | import _winapi                                             | programs          |
        | from distutils.spawn import spawn                          | programs          |
        | loop.subprocess_shell(p, 'x')                              | programs          |
        | loop.create_connection(p, 'h', 1)                          | network           |
        | globals()['__builtins__'].eval('1')                        | load code, unread |

      Examples: Unread
        | code                                                       | abilities         |
        | import os; getattr(os, 'sys' + 'tem')('x')                 | unread            |
        | import os; f(os)                                           | unread            |
        | import os; vars(os)[name]('x')                             | unread            |
        | globals()['x' + y]()                                       | unread            |
        | import sys; sys.modules['o' + 's'].system('x')             | unread            |
        | from os import *                                           | unread            |
        | ().__class__.__base__.__subclasses__()                     | unread            |
        | __import__('o' + 's')                                      | load code, unread |
        | # coding: rot13                                            | unread            |
        | def (                                                      | unread            |
        | import os; os.__getattribute__('sys' + 'tem')('x')         | unread            |
        | import os; os.__dict__['sys' + 'tem']('x')                 | unread            |
        | g = globals; g()                                           | unread            |
        | g = globals(); g[name]                                     | unread            |
        | g = globals(); g['__buil' + 'tins__']                      | unread            |
        | getattr(f, '__globals__')                                  | unread            |

      Examples: Nothing in it
        | code                                                       | abilities         |
        | import os.path; os.path.join('a', 'b')                     | nothing           |
        | import re; re.compile('x')                                 | nothing           |
        | import urllib.parse                                        | nothing           |
        | from importlib import metadata                             | nothing           |
        | getattr(self, name)                                        | nothing           |
        | import sys; sys.modules[__name__]                          | nothing           |
        | def f(os=None): pass                                       | nothing           |
        | import types; isinstance(f, types.FunctionType)            | nothing           |
        | def f(globals): return g(globals)                          | nothing           |
        | self.__dict__[name]                                        | nothing           |
        | import os; os.environ['HOME']                              | environment       |

    Scenario: A name that could stand for too much is unread, not followed for ever
      When I read a "python" file that names 60 modules alike
      Then it is able to: unread

  @rule:reads_javascript.names
  Rule: A JavaScript name is followed to what it means, and one made at run time is unread

    Scenario Outline: JavaScript: <code>
      When I read the "javascript" file `<code>`
      Then it is able to: <abilities>

      Examples: Found
        | code                                                       | abilities         |
        | require("child_process")                                   | programs          |
        | import {spawn} from 'node:child_process'                   | programs          |
        | export * from 'http'                                       | network           |
        | const r = require; r('child_process')                      | programs          |
        | const r = require.bind(null); r('child_process')           | programs          |
        | process.binding('spawn_sync')                              | load code         |
        | const {binding: b} = process; b('spawn_sync')              | load code         |
        | import p from 'process'; p.binding('spawn_sync')           | load code         |
        | import {default as p} from 'process'; p.binding('x')       | load code         |
        | import {binding as b} from 'process'; b('spawn_sync')      | load code         |
        | globalThis.fetch('u')                                      | network           |
        | globalThis['fetch']('u')                                   | network           |
        | (function(root) { root.fetch('u') })(self)                 | network           |
        | (0, eval)('x')                                             | load code         |
        | new Function('x')()                                        | load code         |
        | x.constructor.constructor('x')()                           | load code         |
        | setTimeout('x', 1)                                         | load code         |
        | require('axios')                                           | network           |
        | { let fetch = 1 } fetch('u')                               | network           |
        | var require; require('child_process')                      | programs          |
        | require.call(null, 'child_process')                        | programs          |
        | require.apply(null, ['child_process'])                     | programs          |
        | (function () { return this })().eval('x')                  | load code         |
        | (function () { return this })().process.binding('x')       | load code         |
        | import * as p from 'process'; p.default.binding('x')       | load code         |
        | const c = (() => {}).constructor; c(text)()                | load code         |
        | const {constructor: c} = () => {}; c(text)()               | load code         |
        | new (async function () {}.constructor)(text)               | load code         |
        | x.constructor.call(null, text)()                           | load code         |
        | process.execve('/bin/sh', [])                              | programs          |
        | import {$} from 'bun'                                      | programs          |
        | require('_http_client')                                    | network           |
        | require('_tls_wrap')                                       | network           |
        | import 'file:///tmp/x.js'                                  | load code         |
        | require('/tmp/x.js')                                       | load code         |

      Examples: Unread
        | code                                                       | abilities         |
        | require('child_' + 'process')                              | unread            |
        | require(name)                                              | unread            |
        | require('child\x5fprocess')                                | unread            |
        | f(require)                                                 | unread            |
        | module.exports = {require}                                 | unread            |
        | export const p = process                                   | unread            |
        | globalThis['ev' + 'al']('x')                               | unread            |
        | process[name]                                              | unread            |
        | const {[name]: x} = process                                | unread            |
        | [][atob('Y29uc3RydWN0b3I=')]                               | unread            |
        | []['con' + 'structor']                                     | unread            |
        | arguments[1]('child_process')                              | unread            |
        | const [e, r] = arguments                                   | unread            |
        | (() => {})[k](text)()                                      | unread            |
        | const k = 'constructor'                                    | unread            |

      Examples: Nothing in it
        | code                                                       | abilities         |
        | const self = this; self[x]                                 | nothing           |
        | function f(fetch) { fetch(1) }                             | nothing           |
        | class A { fetch() {} }                                     | nothing           |
        | typeof fetch === 'function'                                | nothing           |
        | x instanceof Function                                      | nothing           |
        | if (typeof require === 'function') require('crypto')       | nothing           |
        | process.env.HOME                                           | environment       |
        | function f() { return arguments[1] }                       | nothing           |
        | new this.constructor(x)                                    | nothing           |
        | f(this.constructor.name)                                   | nothing           |

    Scenario: A template string is as plain as any other
      When I read the "javascript" file:
        """
        require(`child_process`)
        """
      Then it is able to: programs

    Scenario: A name written in escapes
      When I read the "javascript" file:
        """
        \u0065val('x')
        """
      Then it is able to: unread

    Scenario Outline: TypeScript's types do nothing: <code>
      When I read the "typescript" file `<code>`
      Then it is able to: <abilities>

      Examples:
        | code                                | abilities |
        | import type {Agent} from 'http'     | nothing   |
        | import {type Agent} from 'http'     | nothing   |
        | import {Agent} from 'http'          | network   |
        | import http = require('http')       | network   |

  @rule:reads_rust.names
  Rule: A Rust path is followed to what it means, inside a macro too, and one a macro finishes is unread

    Scenario Outline: Rust: <code>
      When I read the "rust" file `<code>`
      Then it is able to: <abilities>

      Examples: Found
        | code                                                                | abilities        |
        | fn f() { std::process::Command::new("x"); }                         | programs         |
        | use std::process as p; fn f() { p::Command::new("x"); }             | programs, unread |
        | use std::process::*;                                                | programs         |
        | fn f() { m!(std::process::Command::new("x")) }                      | programs         |
        | use std::{net::{IpAddr, TcpStream}};                                | network          |
        | fn f() { reqwest::get("u"); }                                       | network          |
        | extern "C" { fn system(); }                                         | native           |
        | include!("x");                                                      | load code        |
        | fn f() { unsafe { g() } }                                           | unsafe           |

      Examples: Unread
        | code                                                                | abilities        |
        | macro_rules! m { ($a:ident) => { std::$a::Command::new() } }        | unread           |
        | #[path = "a.txt"] mod a;                                            | unread           |

      Examples: Nothing in it
        | code                                                                | abilities        |
        | use std::net::IpAddr;                                               | nothing          |
        | fn f() { std::process::exit(1); }                                   | nothing          |
        | extern "C" fn f() {}                                                | nothing          |

  @rule:syntax.same
  Rule: A file is the same when only its comments and layout differ

    Scenario Outline: <what>
      When I read "<one>" and "<other>" as "<language>"
      Then they are <result>

      Examples:
        | what                    | language   | one                     | other                         | result    |
        | A comment               | python     | x = 1                   | x = 1  # one                  | the same  |
        | Spaces                  | javascript | f(1,2)                  | f( 1, 2 )                     | the same  |
        | A line out of its block | python     | if a:\n  b()\n  c()     | if a:\n  b()\nc()             | different |
        | A string                | javascript | f('a b')                | f('a  b')                     | different |
        | A line break that ends  | javascript | () => { return x }      | () => { return\n x }          | different |

    Scenario Outline: <language>: a comment that ends where its parser sees no end, at <sign>
      When I read the "<language>" file `<code>`, with <sign> for each ⏎
      Then it is able to: <abilities>
      And it is not the same as `<comment>`

      Examples:
        | language   | sign   | code                              | comment | abilities |
        | python     | U+000D | # hi⏎import os; os.system('x')    | # hi    | unread    |
        | javascript | U+2028 | #!/bin/node⏎require('http')       | #!/bin/node | unread |
        | javascript | U+2029 | #!/bin/node⏎require('http')       | #!/bin/node | unread |
        | javascript | U+2028 | // hi⏎require('http')             | // hi   | network   |

  @rule:external.gains
  Rule: What a release gained is held against the version we have, not the one before it

    Background:
      Given an npm package "left" 1.0.0 with:
        | file         | holds                                      |
        | package.json | {"name": "left", "version": "1.0.0"}       |
        | index.js     | module.exports = (a) => a                  |
        | lib/net.js   | const http = require('http'); http.get(u)  |

    Scenario: A file gains an ability, and a file that is new comes with some
      Given its version 1.3.0 also has:
        | file         | holds                                      |
        | package.json | {"name": "left", "version": "1.3.0"}       |
        | index.js     | require('child_process').exec('x')         |
        | lib/more.js  | require('http')                            |
      When I run external on 1.3.0, having 1.0.0
      Then the result is:
        """
        left 1.3.0 (npm), against 1.0.0: 1 of 3 files as they were
          network: lib/more.js (line 1: http)
          programs: index.js (line 1: child_process)  (the package's first)
        """

    Scenario: A package that is new to us is reported whole
      When I run external on 1.0.0
      Then the result is:
        """
        left 1.0.0 (npm), new to us, so all it can do: 0 of 2 files as they were
          network: lib/net.js (line 1: http)
        """

    Scenario: A release that changed nothing that runs
      Given its version 1.0.1 also has:
        | file         | holds                                      |
        | package.json | {"name": "left", "version": "1.0.1"}       |
        | index.js     | module.exports = (a) => a // the same      |
        | README.md    | Better words                               |
      When I run external on 1.0.1, having 1.0.0
      Then the result is:
        """
        left 1.0.1 (npm), against 1.0.0: 2 of 2 files as they were
          gained nothing
        """

    Scenario Outline: What runs by itself: <what>
      Given its version 1.0.1 also has:
        | file         | holds                                                          |
        | package.json | {"name": "left", "version": "1.0.1", "scripts": {<scripts>}}   |
        | <file>       | <holds>                                                        |
      When I run external on 1.0.1, having 1.0.0
      Then the result includes "<says>"

      Examples:
        | what                       | scripts                         | file        | holds | says                                              |
        | a script at install        | "postinstall": "node setup.js"  | setup.js    | x()   | runs by itself: postinstall: node setup.js        |
        | a compiler, by a file      |                                 | binding.gyp | {}    | runs by itself: install: node-gyp rebuild         |
        | a script it names          | "install": "npm run it", "it": "x" | a.md     | x     | runs by itself: install: npm run it; it: x        |
        | a package's inside it      |                                 | node_modules/@a/b/package.json | {"scripts": {"install": "x"}} | runs by itself: node_modules/@a/b/install: x |

    Scenario Outline: The script at install is as it was, and <what> is not
      Given an npm package "right" 1.0.0 with:
        | file         | holds                                                                                |
        | package.json | {"name": "right", "version": "1.0.0", "scripts": {"install": "<script>", "setup": "a"}} |
        | <file>       | one()                                                                                |
      And its version 1.0.1 also has:
        | file         | holds                                                                                |
        | package.json | {"name": "right", "version": "1.0.1", "scripts": {"install": "<script>", "setup": "<setup>"}} |
        | <file>       | <holds>                                                                              |
      When I run external on 1.0.1, having 1.0.0
      Then the result includes "runs by itself: install: <script>"

      Examples:
        | what                 | script           | file        | setup | holds |
        | the file it runs     | node setup       | setup.js    | a     | two() |
        | a script it names    | npm run setup    | setup.js    | b     | one() |
        | a build it starts    | node-gyp rebuild | binding.gyp | a     | two() |

    Scenario Outline: A file that can't be read whole is named each time it changes: <file>
      Given an npm package "right" 1.0.0 with:
        | file         | holds                                      |
        | package.json | {"name": "right", "version": "1.0.0"}      |
        | <file>       | <one>                                      |
      And its version 1.0.1 also has:
        | file         | holds                                      |
        | package.json | {"name": "right", "version": "1.0.1"}      |
        | <file>       | <other>                                    |
      When I run external on 1.0.1, having 1.0.0
      Then the result includes "<says>"

      Examples:
        | file        | one     | other                         | says                                          |
        | broken.js   | var = ; | var = ; require('http')       | unread: broken.js (doesn't parse)             |
        | meson.build | a       | b                             | unread: meson.build (read by a build, not here) |
        | src/a.h     | a       | b                             | unread: src/a.h (read by a build, not here)   |
        | go.sh       | a       | b                             | programs: go.sh (a script for another program) |

    Scenario Outline: Also named: <what>
      Given its version 1.0.1 also has:
        | file         | holds                                                           |
        | package.json | {"name": "left", "version": "1.0.1"<also>}                      |
        | <file>       | <holds>                                                         |
      When I run external on 1.0.1, having 1.0.0
      Then the result includes "<says>"

      Examples:
        | what                               | also                                    | file       | holds                   | says                                   |
        | a package it did not need          | , "dependencies": {"easy-day": "^1.0"}  | a.md       | x                       | needs: easy-day ^1.0                   |
        | an address it did not hold         |                                         | index.js   | f('https://a.example/x') | addresses: a.example                  |
        | a file that isn't there            |                                         | index.js   | require('./notes.txt')  | gained nothing                         |
        | an archive in the archive          |                                         | a.zip      | PK                      | unread: a.zip                          |
        | a shell script                     |                                         | a.sh       | x                       | programs: a.sh                         |
        | a command called "types"           | , "bin": {"types-of": "./a.txt"}        | a.txt      | require('http')         | network: a.txt                         |
        | styles that are code               | , "main": "./a.css"                     | a.css      | require('http')         | network: a.css                         |
        | styles that are styles             | , "exports": {"./a.css": "./a.css"}     | a.css      | a { color: red }        | gained nothing                         |
        | styles that a bundler takes        |                                         | index.js   | import './a.css'        | gained nothing                         |
        | another package's styles, as code  |                                         | index.js   | require('b/a.css')      | unread: index.js (line 1: b/a.css as code) |
        | a folder's package.json, broken    |                                         | lib/package.json | {                 | unread: lib/package.json (it can't be read) |

    Scenario: Text loaded as code is read as code
      Given its version 1.0.1 also has:
        | file         | holds                                      |
        | package.json | {"name": "left", "version": "1.0.1"}       |
        | index.js     | require('./notes.txt')                     |
        | notes.txt    | require('child_process')                   |
      When I run external on 1.0.1, having 1.0.0
      Then the result includes "programs: notes.txt (line 1: child_process)"

    Scenario Outline: Text loaded by a package's name is code: <what>
      Given its version 1.0.1 also has:
        | file                          | holds                                               |
        | package.json                  | {"name": "left", "version": "1.0.1"<settings>}      |
        | lib/index.js                  | require('<name>')                                   |
        | <file>                        | require('child_process')                            |
        | node_modules/dep/package.json | {"name": "dep", "exports": {"./x/*": "./y/*.txt"}}  |
      When I run external on 1.0.1, having 1.0.0
      Then the result includes "programs: <file> (line 1: child_process)"

      Examples:
        | what                             | settings                            | name         | file                          |
        | a package inside this one        |                                     | dep/a.txt    | node_modules/dep/a.txt        |
        | one with a scope                 |                                     | @s/dep/a.txt | node_modules/@s/dep/a.txt     |
        | one beside the file              |                                     | dep/a.txt    | lib/node_modules/dep/a.txt    |
        | one that names files by a star   |                                     | dep/x/a      | node_modules/dep/y/a.txt      |
        | this one, by a star              | , "exports": {"./*": {"node": ["./*.txt"]}} | left/a | a.txt                       |
        | this one's own short name        | , "imports": {"#*": "./b/*.txt"}    | #a           | b/a.txt                       |
        | another's, by a short name       | , "imports": {"#a": "dep/a.txt"}    | #a           | node_modules/dep/a.txt        |
        | another's, by a star             | , "imports": {"#*": "dep/x/*"}      | #a           | node_modules/dep/y/a.txt      |

    Scenario Outline: What a folder's own package.json names is code: <folder>
      Given its version 1.0.1 also has:
        | file                  | holds                                      |
        | package.json          | {"name": "left", "version": "1.0.1"}       |
        | <folder>/package.json | {"main": "a.txt"}                          |
        | <folder>/a.txt        | require('child_process')                   |
      When I run external on 1.0.1, having 1.0.0
      Then the result includes "programs: <folder>/a.txt (line 1: child_process)"

      Examples:
        | folder           |
        | lib              |
        | node_modules/dep |

    Scenario: Styles that are required are code, and unread when they don't parse
      Given its version 1.0.1 also has:
        | file         | holds                                      |
        | package.json | {"name": "left", "version": "1.0.1"}       |
        | index.js     | require('./a.css')                         |
        | a.css        | a { color: red }                           |
      When I run external on 1.0.1, having 1.0.0
      Then the result includes "unread: a.css (doesn't parse)"

    Scenario: Types a checker reads run nothing, unless the package loads them as code
      Given its version 1.0.1 also has:
        | file         | holds                                                                                       |
        | package.json | {"name": "left", "version": "1.0.1", "exports": {"types": "./a.d.ts", "default": "./b.d.ts"}} |
        | a.d.ts       | import {Agent} from 'http'                                                                  |
        | b.d.ts       | require('child_process')                                                                    |
      When I run external on 1.0.1, having 1.0.0
      Then the result is:
        """
        left 1.0.1 (npm), against 1.0.0: 2 of 3 files as they were
          programs: b.d.ts (line 1: child_process)  (the package's first)
        """

    Scenario: A line nobody reads
      Given its version 1.0.1 has a line of 5000 characters in "index.js"
      When I run external on 1.0.1, having 1.0.0
      Then the result includes "lines nobody reads: index.js"

  @rule:release.kinds
  Rule: A wheel, a source archive and a crate are read by what each runs by itself

    Scenario: A wheel's .pth file, plugin and new import name
      Given a wheel "left" 1.0 with:
        | file             | holds |
        | left/__init__.py | x = 1 |
      And a wheel "left" 1.1 with:
        | file                             | holds                                           |
        | left/__init__.py                 | x = 1                                           |
        | requests/__init__.py             | y = 1                                           |
        | left.pth                         | import os; os.system('x')                       |
        | left-1.1.dist-info/entry_points.txt | [console_scripts]\nleft = left:main\n[pytest11]\nleft = left.plugin |
      When I run external on the wheel 1.1, having 1.0
      Then the result is:
        """
        left 1.1 (pypi), against 1.0: 1 of 2 files as they were
          runs by itself: left.pth: import os; os.system('x')
          runs by itself: plugin of pytest11: left = left.plugin
          imported as: requests
        """

    Scenario Outline: What Python runs at every start: <file>
      Given a wheel "left" 1.1 with:
        | file   | holds |
        | <file> | x = 1 |
      When I run external on it
      Then the result includes "runs by itself: <file>: x = 1"

      Examples:
        | file                      |
        | usercustomize.py          |
        | sitecustomize/__init__.py |

    Scenario: A .pth file that a wheel puts beside the packages itself
      Given a wheel "left" 1.1 with:
        | file                                                    | holds     |
        | left-1.1.data/data/lib/python3.12/site-packages/run.pth | import os |
      When I run external on it
      Then the result includes "site-packages/run.pth: import os"

    Scenario: A source archive's setup.py
      Given a source archive "left" 1.1 with:
        | file     | holds                    |
        | setup.py | import subprocess        |
      When I run external on it
      Then the result includes "runs by itself: setup.py: runs when it is built"
      And the result includes "programs: setup.py (line 1: subprocess)"

    Scenario: A crate's build script, whatever it is called, and a macro crate
      Given a crate "left" 1.1.0 with:
        | file       | holds                                                                                   |
        | Cargo.toml | [package]\nname = "left"\nversion = "1.1.0"\nbuild = "make.txt"\n[lib]\nproc-macro = true\n[build-dependencies]\ncc = "1" |
        | make.txt   | fn main() { std::process::Command::new("x"); }                                          |
      When I run external on it
      Then the result is:
        """
        left 1.1.0 (crates), new to us, so all it can do: 0 of 1 files as they were
          runs by itself: make.txt: a build script
          runs by itself: proc-macro: runs inside the compiler
          programs: make.txt (line 1: std::process::Command::new)
          needs: cc 1
        """

    Scenario: A crate's name for another package is followed to that package
      Given a crate "left" 1.1.0 with:
        | file       | holds                                                                                   |
        | Cargo.toml | [package]\nname = "left"\nversion = "1.1.0"\n[dependencies]\nz = { package = "libc", version = "0.2" } |
        | src/lib.rs | fn f() { z::system(0); }                                                                |
      When I run external on it
      Then the result includes "native: src/lib.rs (line 1: libc::system)"
      And the result includes "needs: libc 0.2"

  @rule:release.refused
  Rule: An archive is never trusted with the disk, the memory or the terminal

    Scenario Outline: <what> is refused
      Given an npm archive with <what>
      When I run external on it
      Then the result includes "<says>"
      And it exits 1

      Examples:
        | what                              | says                                      |
        | a file outside its folder         | names a file outside its own folder       |
        | a link                            | holds a link                              |
        | a file held twice, and different  | holds 'index.js' twice                    |
        | a file named like a folder        | holds a file named like a folder          |
        | a header without its mark         | that its installer may read differently   |
        | a file that unpacks past the limit | unpacks to more than                     |
        | a broken package.json             | package.json can't be read                |
        | bytes that are no archive         | can't be unpacked                         |
        | more files after an empty block   | goes on after its end                     |
        | more files after a broken header  | goes on after its end                     |

    Scenario: A source archive with a file beside its folder is refused
      Given a source archive with a "setup.py" beside its folder
      When I run external on it
      Then the result includes "it isn't one folder"
      And it exits 1

    Scenario: A file made to be slow is unread, and the rest is still read
      Given an npm archive whose "index.js" is nested 3000 deep, beside one that starts programs
      When I run external on it
      Then the result includes "unread: index.js (too tangled to follow)"
      And the result includes "programs: other.js"

    Scenario Outline: A chain of <length> <what> is read once, not over and over
      When I read a "<language>" file that is `<start>` and <length> times `<link>`
      Then it took fewer than <steps> steps

      Examples:
        | what  | length | language   | start | link     | steps |
        | calls | 40     | javascript | (1)   | .call(1) | 5000  |
        | names | 200    | javascript | a     | .a       | 5000  |
        | names | 200    | python     | a     | .a       | 5000  |

    Scenario Outline: A list gone through again for each thing in it is too tangled: <what>
      When I read a "<language>" file that is `<start>` and <length> times `<link>` and `<end>`
      Then it was not read whole

      Examples:
        | what       | language   | length | start                    | link       | end |
        | arguments  | javascript | 20000  | (function () {})(process | ,process   | )   |
        | parameters | python     | 4000   | f = lambda a             | ,a=globals | : 1 |

    Scenario: An archive outside the working directory and the temporary ones is refused
      When I run external on "/etc/passwd.tgz"
      Then the result includes "NEW (/etc/passwd.tgz) must be in the working directory or a temporary directory"
      And it exits 2

    Scenario: A file the reader fails on is unread, and the rest is still read
      Given an npm archive whose "index.js" breaks the reader, beside one that starts programs
      When I run external on it
      Then the result includes "unread: index.js (the reader failed: ValueError)"
      And the result includes "programs: other.js"

    Scenario: Text loaded as code that the reader fails on is unread too
      Given an npm archive whose "main.txt" breaks the reader, beside one that starts programs
      When I run external on it
      Then the result includes "unread: main.txt (the reader failed: ValueError)"

    Scenario: A name with a terminal's own codes in it is written out
      Given an npm archive with a file named by an escape code
      When I run external on it
      Then the result includes "\u001b[2K.js"

    Scenario: Another package is no earlier version
      Given an npm package "left" 1.0.0 with:
        | file         | holds                                 |
        | package.json | {"name": "left", "version": "1.0.0"}  |
      And an npm package "right" 2.0.0 with:
        | file         | holds                                 |
        | package.json | {"name": "right", "version": "2.0.0"} |
      When I run external on 2.0.0, having 1.0.0
      Then the result includes "left from npm is not an earlier right from npm"
      And it exits 1

  @rule:__main__.extra
  Rule: Only the extra brings the parsers

    Scenario: Without them the command says what to install
      Given the parsers are not installed
      When I run external on any archive
      Then the result includes "install pubdep[external]"
      And it exits 2

    Scenario: No other command needs them
      When pubdep starts
      Then no parser is loaded
      And no module but these imports a parser: syntax, reads_python, reads_javascript
