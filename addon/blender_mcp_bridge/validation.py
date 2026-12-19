"""Bounded input validation helpers shared by add-on handlers."""

import math


MAX_VECTOR_COMPONENT = 1_000_000.0
MAX_VECTOR_LIST = 10000


def mapping(value, label="params"):
    if not isinstance(value, dict):
        raise ValueError("%s must be a JSON object." % label)
    return value


def optional_mapping(params, key):
    value = params.get(key)
    if value is None:
        return {}
    return mapping(value, key)


def text(value, label, minimum=1, maximum=128, strip=True):
    if not isinstance(value, str):
        raise ValueError("%s must be a string." % label)
    if strip:
        value = value.strip()
    if not minimum <= len(value) <= maximum:
        raise ValueError("%s must contain %d to %d characters." % (label, minimum, maximum))
    if "\x00" in value:
        raise ValueError("%s must not contain null bytes." % label)
    return value


def optional_text(params, key, default=None, minimum=1, maximum=128):
    value = params.get(key, default)
    if value is None:
        if default is None:
            return None
        return default
    return text(value, key, minimum=minimum, maximum=maximum)


def boolean(value, label):
    if not isinstance(value, bool):
        raise ValueError("%s must be a boolean." % label)
    return value


def optional_boolean(params, key, default=None):
    value = params.get(key, default)
    if value is None:
        if default is None:
            return None
        return default
    return boolean(value, key)


def integer(value, label, minimum=None, maximum=None):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("%s must be an integer." % label)
    if minimum is not None and value < minimum:
        raise ValueError("%s must be at least %s." % (label, minimum))
    if maximum is not None and value > maximum:
        raise ValueError("%s must be at most %s." % (label, maximum))
    return value


def optional_int(params, key, default=None, minimum=None, maximum=None):
    value = params.get(key, default)
    if value is None:
        if default is None:
            return None
        return default
    return integer(value, key, minimum, maximum)


def number(value, label, minimum=None, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("%s must be a finite number." % label)
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("%s must be a finite number." % label)
    if minimum is not None and value < minimum:
        raise ValueError("%s must be at least %s." % (label, minimum))
    if maximum is not None and value > maximum:
        raise ValueError("%s must be at most %s." % (label, maximum))
    return value


def optional_number(params, key, default=None, minimum=None, maximum=None):
    value = params.get(key, default)
    if value is None:
        if default is None:
            return None
        return default
    return number(value, key, minimum, maximum)


def vector(value, label, dimensions=3, minimum=None, maximum=None):
    if not isinstance(value, (list, tuple)) or len(value) != dimensions:
        raise ValueError("%s must contain exactly %d numbers." % (label, dimensions))
    if maximum is None:
        maximum = MAX_VECTOR_COMPONENT
    if minimum is None:
        minimum = -MAX_VECTOR_COMPONENT
    result = [number(component, label, minimum, maximum) for component in value]
    return result


def optional_vector(params, key, default=None, dimensions=3, minimum=None, maximum=None):
    value = params.get(key, default)
    if value is None:
        if default is None:
            return None
        return default
    return vector(value, key, dimensions, minimum, maximum)


def vector_list(value, label, dimensions=3, minimum=-MAX_VECTOR_COMPONENT, maximum=MAX_VECTOR_COMPONENT):
    if not isinstance(value, (list, tuple)):
        raise ValueError("%s must be a list of vectors." % label)
    if len(value) > MAX_VECTOR_LIST:
        raise ValueError("%s exceeds the %d-item limit." % (label, MAX_VECTOR_LIST))
    return [vector(item, "%s[%d]" % (label, index), dimensions, minimum, maximum) for index, item in enumerate(value)]


def color(value, label, minimum=0.0, maximum=1.0):
    if not isinstance(value, (list, tuple)) or len(value) not in (3, 4):
        raise ValueError("%s must contain three or four numbers." % label)
    result = [number(component, label, minimum, maximum) for component in value]
    if len(result) == 3:
        result.append(1.0)
    return result


def optional_color(params, key, default=None):
    value = params.get(key, default)
    if value is None:
        if default is None:
            return None
        return default
    return color(value, key)


def json_safe(value, depth=0, max_items=200, max_depth=8):
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else repr(value)
    if depth >= max_depth:
        return repr(value)[:1000]
    if isinstance(value, dict):
        items = list(value.items())[:max_items]
        return {str(key)[:256]: json_safe(item, depth + 1, max_items, max_depth) for key, item in items}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(item, depth + 1, max_items, max_depth) for item in list(value)[:max_items]]
    try:
        length = len(value)
    except (AttributeError, TypeError):
        length = None
    if length is not None:
        try:
            items = list(value)[:max_items]
            if all(isinstance(item, (str, bool, int, float, type(None))) or hasattr(item, "__iter__") for item in items):
                return [json_safe(item, depth + 1, max_items, max_depth) for item in items]
        except (AttributeError, TypeError, ValueError):
            pass
    try:
        result = float(value)
        if math.isfinite(result):
            return result
    except (AttributeError, TypeError, ValueError):
        pass
    return repr(value)[:1000]
