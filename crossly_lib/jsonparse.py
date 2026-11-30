"""A strict JSON parser that keeps the offset of every node, like jsonc-parser's parseTree.

Plain Python, no Sublime imports, so it is unit-tested outside the editor. Offsets are indices into
the text as a Python string, which are code points: the same unit as Sublime's view points.
"""
import json.decoder
import re

_WS = re.compile(r'[ \t\n\r]*')
_NUMBER = re.compile(r'-?(?:0|[1-9][0-9]*)(\.[0-9]+)?([eE][-+]?[0-9]+)?')


class JsonSyntaxError(ValueError):
    def __init__(self, message, offset, text):
        line = text.count('\n', 0, offset) + 1
        column = offset - (text.rfind('\n', 0, offset) + 1) + 1
        super().__init__('{} (line {}, column {})'.format(message, line, column))
        self.offset = offset
        self.line = line
        self.column = column
        self.reason = message


class Node:
    """type: object | array | property | string | number | boolean | null.

    A property node has children [key, value]; an object's children are property nodes.
    """

    __slots__ = ('type', 'offset', 'length', 'value', 'children', 'parent')

    def __init__(self, type_, offset, parent=None):
        self.type = type_
        self.offset = offset
        self.length = 0
        self.value = None
        self.children = []
        self.parent = parent

    @property
    def end(self):
        return self.offset + self.length

    def __repr__(self):
        return 'Node({}, {}..{})'.format(self.type, self.offset, self.end)


class _Parser:
    def __init__(self, text):
        self.text = text
        self.i = 0

    def fail(self, message, at=None):
        raise JsonSyntaxError(message, self.i if at is None else at, self.text)

    def ws(self):
        self.i = _WS.match(self.text, self.i).end()

    def value(self, parent):
        self.ws()
        t = self.text
        if self.i >= len(t):
            self.fail('Expecting value')
        c = t[self.i]
        if c == '{':
            return self.obj(parent)
        if c == '[':
            return self.arr(parent)
        if c == '"':
            return self.string(parent)
        for word, typ, val in (('true', 'boolean', True), ('false', 'boolean', False), ('null', 'null', None)):
            if t.startswith(word, self.i):
                n = Node(typ, self.i, parent)
                n.value = val
                n.length = len(word)
                self.i += len(word)
                return n
        m = _NUMBER.match(t, self.i)
        if m and m.end() > self.i:
            n = Node('number', self.i, parent)
            s = m.group(0)
            n.value = float(s) if (m.group(1) or m.group(2)) else int(s)
            n.length = len(s)
            self.i = m.end()
            return n
        self.fail('Expecting value')

    def string(self, parent):
        n = Node('string', self.i, parent)
        try:
            n.value, end = json.decoder.scanstring(self.text, self.i + 1, True)
        except json.decoder.JSONDecodeError as e:
            self.fail(e.msg, e.pos)
        n.length = end - n.offset
        self.i = end
        return n

    def obj(self, parent):
        n = Node('object', self.i, parent)
        self.i += 1
        self.ws()
        if self.text.startswith('}', self.i):
            self.i += 1
            n.length = self.i - n.offset
            return n
        while True:
            self.ws()
            if not self.text.startswith('"', self.i):
                self.fail('Expecting property name enclosed in double quotes')
            prop = Node('property', self.i, n)
            key = self.string(prop)
            self.ws()
            if not self.text.startswith(':', self.i):
                self.fail("Expecting ':' delimiter")
            self.i += 1
            val = self.value(prop)
            prop.children = [key, val]
            prop.length = val.end - prop.offset
            n.children.append(prop)
            self.ws()
            if self.text.startswith(',', self.i):
                self.i += 1
                continue
            if self.text.startswith('}', self.i):
                self.i += 1
                n.length = self.i - n.offset
                return n
            self.fail("Expecting ',' delimiter")

    def arr(self, parent):
        n = Node('array', self.i, parent)
        self.i += 1
        self.ws()
        if self.text.startswith(']', self.i):
            self.i += 1
            n.length = self.i - n.offset
            return n
        while True:
            n.children.append(self.value(n))
            self.ws()
            if self.text.startswith(',', self.i):
                self.i += 1
                continue
            if self.text.startswith(']', self.i):
                self.i += 1
                n.length = self.i - n.offset
                return n
            self.fail("Expecting ',' delimiter")


def parse_tree(text):
    """Parse `text` into a Node tree. Raises JsonSyntaxError on invalid JSON. A leading BOM is skipped."""
    p = _Parser(text)
    if text.startswith('﻿'):
        p.i = 1
    root = p.value(None)
    p.ws()
    if p.i != len(text):
        p.fail('Extra data')
    return root


def to_value(node):
    """The plain Python value of a node (dicts keep the last duplicate key, as JSON.parse does)."""
    if node.type == 'object':
        return {p.children[0].value: to_value(p.children[1]) for p in node.children}
    if node.type == 'array':
        return [to_value(c) for c in node.children]
    return node.value


def find_node(root, segments):
    """The node at a path of keys and indices, or None (jsonc-parser findNodeAtLocation)."""
    node = root
    for seg in segments:
        if node is None:
            return None
        if node.type == 'object' and isinstance(seg, str):
            node = next((p.children[1] for p in node.children if p.children[0].value == seg), None)
        elif node.type == 'array' and isinstance(seg, int) and not isinstance(seg, bool):
            node = node.children[seg] if 0 <= seg < len(node.children) else None
        else:
            return None
    return node


def location(root, offset):
    """Where `offset` is: (path, node, at_key). `node` is the innermost node that contains it.

    Like jsonc-parser's getLocation: on a property key the path ends with that key and at_key is True;
    inside a value the path is the value's path.
    """
    path = []
    node = root
    if root is None or not (root.offset <= offset < root.end):
        return [], None, False
    while True:
        if node.type == 'object':
            for prop in node.children:
                key, val = prop.children
                if key.offset <= offset < key.end:
                    return path + [key.value], key, True
                if val.offset <= offset < val.end:
                    path = path + [key.value]
                    node = val
                    break
            else:
                return path, node, False
        elif node.type == 'array':
            for i, child in enumerate(node.children):
                if child.offset <= offset < child.end:
                    path = path + [i]
                    node = child
                    break
            else:
                return path, node, False
        else:
            return path, node, False
