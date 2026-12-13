"""Configuration handling for litematic2stl.

The Minecraft path the user points at is remembered in `config.ini` next to
the server so the folder only has to be picked once.
"""
import configparser
import os

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.ini')

DEFAULTS = {
    'minecraft': {
        'path': '',
        'resourcepack': '',
        'texture_size': '16',
    },
    'render': {
        'mode': 'plain',
    },
    'export': {
        'unit_mm': '10',
    },
}


def _parser():
    cfg = configparser.ConfigParser()
    cfg.read_dict(DEFAULTS)
    if os.path.isfile(CONFIG_PATH):
        try:
            cfg.read(CONFIG_PATH, encoding='utf-8')
        except Exception:
            pass
    return cfg


def load_config():
    cfg = _parser()
    out = {}
    for section in cfg.sections():
        out[section] = dict(cfg[section])
    return out


def save_config(values):
    """Merge `values` into config.ini and return the stored config."""
    cfg = _parser()
    for section, items in values.items():
        if not cfg.has_section(section):
            cfg.add_section(section)
        for key, value in items.items():
            cfg.set(section, key, '' if value is None else str(value))
    tmp = CONFIG_PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        cfg.write(f)
    os.replace(tmp, CONFIG_PATH)
    return load_config()


def texture_size():
    """Target texture size in pixels; 0 means keep the original size."""
    try:
        v = int(load_config().get('minecraft', {}).get('texture_size', '16') or 0)
    except (TypeError, ValueError):
        v = 16
    return max(v, 0)


def unit_mm():
    """Millimetres per block used for the 3MF export."""
    try:
        v = float(load_config().get('export', {}).get('unit_mm', '10') or 10)
    except (TypeError, ValueError):
        v = 10.0
    return v if v > 0 else 10.0
