"""Change one approved YAML value while preserving surrounding text and comments."""
import copy

import yaml


def _node(node, key):
    if isinstance(key, int):
        return node.value[key]
    matches = [v for k, v in node.value if k.value == key]
    if len(matches) > 1:
        raise ValueError("Duplicate settings. Confirm the intended entry before editing.")
    return matches[0] if matches else None


def change(text, path, value):
    """Replace an existing node, or append a key to its parent mapping."""
    if any(isinstance(t, (yaml.tokens.AnchorToken, yaml.tokens.AliasToken)) for t in yaml.scan(text)):
        raise ValueError("Cannot safely edit settings using YAML anchors. Nothing saved.")
    raw = yaml.safe_load(text)
    expected = copy.deepcopy(raw)
    parent = yaml.compose(text)
    dest = expected
    for key in path[:-1]:
        parent = _node(parent, key)
        dest = dest[key]
    key = path[-1]
    dest[key] = value
    target = _node(parent, key)
    rendered = yaml.safe_dump(value, default_flow_style=True, allow_unicode=True,
                              sort_keys=False, width=1000000).split("\n...")[0].rstrip()
    if target is None:
        if parent.flow_style:
            i = parent.end_mark.index - 1
            result = text[:i] + (", " if parent.value else "") + key + ": " + rendered + text[i:]
        else:
            i = parent.start_mark.index
            result = text[:i] + key + ": " + rendered + "\n" + " "*parent.start_mark.column + text[i:]
    else:
        i, j = target.start_mark.index, target.end_mark.index
        # YAML block end marks can include trailing comments and whitespace.
        tokens = [t for t in yaml.scan(text) if t.start_mark.index >= i and t.end_mark.index <= j
                  and t.start_mark.index < t.end_mark.index]
        if tokens:
            j = tokens[-1].end_mark.index
        old = text[i:j]
        if "\n" in old and "#" in old:
            # Preserve comments as comments, never reinterpret quoted secret values.
            comments = []
            for offset, char in enumerate(old, i):
                if char == "#" and not any(t.start_mark.index <= offset < t.end_mark.index for t in tokens):
                    if "\n" not in text[offset:j]:
                        continue
                    line = text[offset:j].split("\n", 1)[0]
                    if not comments or comments[-1][0] < offset:
                        comments.append((offset + len(line), line))
            rendered += "".join("\n" + " "*target.start_mark.column + line for _, line in comments)
        result = text[:i] + (" " if i and text[i-1] == ":" else "") + rendered + text[j:]
    if yaml.safe_load(result) != expected:
        raise ValueError("Cannot preserve unrelated settings. Nothing written.")
    return result
