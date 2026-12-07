import json
import ast


# -------------------------
# REQUIRED JSON KEYS
# -------------------------

REQUIRED_KEYS = [
    "strategy",
    "python"
]

STRATEGY_KEYS = [
    "name",
    "description",
    "market",
    "symbol",
    "timeframe",
    "entry",
    "exit",
    "risk"
]


# -------------------------
# BANNED IMPORTS
# -------------------------

BANNED_IMPORTS = [
    "subprocess",
    "pickle",
]


# -------------------------
# JSON VALIDATION
# -------------------------

def validate_json(response: str):
    try:
        data = json.loads(response)
        return True, data
    except json.JSONDecodeError as e:
        return False, f"Invalid JSON: {e}"


# -------------------------
# SCHEMA VALIDATION
# -------------------------

def validate_schema(data):

    for key in REQUIRED_KEYS:
        if key not in data:
            return False, f"Missing key: {key}"

    strategy = data["strategy"]

    for key in STRATEGY_KEYS:
        if key not in strategy:
            return False, f"Missing strategy key: {key}"

    return True, "OK"


# -------------------------
# PYTHON SYNTAX VALIDATION
# -------------------------

def validate_python(code: str):
    try:
        ast.parse(code)
        return True, "OK"
    except SyntaxError as e:
        return False, str(e)


# -------------------------
# REQUIRED FUNCTIONS
# -------------------------

def validate_functions(code: str):

    tree = ast.parse(code)

    functions = [
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    ]

    required = [
        "main",
    ]

    missing = []

    for fn in required:
        if fn not in functions:
            missing.append(fn)

    if missing:
        return False, f"Missing functions: {missing}"

    return True, "OK"


# -------------------------
# IMPORT VALIDATION
# -------------------------

def validate_imports(code: str):

    tree = ast.parse(code)

    imports = []

    for node in tree.body:

        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)

        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module)

    return imports


def validate_banned_imports(imports):

    for imp in imports:

        if imp in BANNED_IMPORTS:
            return False, f"Banned import used: {imp}"

    return True, "OK"


# -------------------------
# MAIN VALIDATOR
# -------------------------

def validate_response(response: str):

    ok, result = validate_json(response)
    if not ok:
        return False, result

    data = result

    ok, result = validate_schema(data)
    if not ok:
        return False, result

    code = data["python"]

    ok, result = validate_python(code)
    if not ok:
        return False, result

    ok, result = validate_functions(code)
    if not ok:
        return False, result

    imports = validate_imports(code)

    ok, result = validate_banned_imports(imports)
    if not ok:
        return False, result

    return True, data