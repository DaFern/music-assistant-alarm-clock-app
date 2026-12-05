"""Install the verified Alexa lost-flow state overlay after the existing overlays."""
import importlib.util
import json
from pathlib import Path


def transform(root, *, validate=compile):
    changes = json.loads(Path(__file__).with_name('alexa_lost_flow_state.json').read_text())
    result = {}
    for name, hunks in changes.items():
        path = root / name
        source = path.read_text() if path.is_file() else None
        for old, new in hunks:
            if old is None and source is None:
                source = new
                continue
            if old is None or source is None or source.count(old) != 1:
                raise RuntimeError(f'Alexa lost-flow source does not match its build anchor: {name}')
            source = source.replace(old, new, 1)
        validate(source, str(path), 'exec')
        result[path] = source
    return result


def main():
    spec = importlib.util.find_spec('music_assistant')
    if not spec or not spec.origin:
        raise RuntimeError('Music Assistant package unavailable')
    for path, source in transform(Path(spec.origin).parent).items():
        path.write_text(source)


if __name__ == '__main__':
    main()
