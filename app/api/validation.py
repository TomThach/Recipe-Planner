"""Reading and checking request input, shared by all the routes.

`Body` reads fields from the JSON body and collects every problem before raising one ValidationError,
so a client sees all of its mistakes in a single 400 response:

    body = Body()
    title = body.text("title", max_length=150)
    is_public = body.boolean("is_public", required=False)
    body.check()   # raises ValidationError if anything above was wrong
"""
from decimal import Decimal, InvalidOperation
from math import ceil

from flask import jsonify, request

from app.errors import ValidationError

MAX_QUANTITY = Decimal("99999999.99")   # largest value a DECIMAL(10,2) column can hold
CENTS = Decimal("0.01")
DEFAULT_PER_PAGE = 20
MAX_PER_PAGE = 100


class _Invalid(Exception):
    """Raised by the parse functions below; Body turns it into a per-field problem."""


# ---- parse functions: take a raw JSON value, return a clean value or raise _Invalid ----

def _as_text(value, max_length, allow_empty=False):
    if not isinstance(value, str):
        raise _Invalid("Must be a string.")
    value = value.strip()
    if not value and not allow_empty:
        raise _Invalid("Must not be empty.")
    if len(value) > max_length:
        raise _Invalid(f"Must be {max_length} characters or fewer.")
    return value


def _as_id(value):
    # bool is a subclass of int in Python, so True would otherwise pass as 1.
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise _Invalid("Must be a positive whole number.")
    return value


def _as_quantity(value, allow_zero=False):
    """A DECIMAL(10,2) amount. Accepts JSON numbers and numeric strings such as "250.00"."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise _Invalid("Must be a number.")
    try:
        quantity = Decimal(str(value))
    except InvalidOperation:
        raise _Invalid("Must be a number.")
    if not quantity.is_finite():
        raise _Invalid("Must be a number.")
    if allow_zero and quantity < 0:
        raise _Invalid("Must be 0 or more.")
    if not allow_zero and quantity <= 0:
        raise _Invalid("Must be greater than 0.")
    if quantity > MAX_QUANTITY:
        raise _Invalid(f"Must be at most {MAX_QUANTITY}.")
    if quantity != quantity.quantize(CENTS):
        raise _Invalid("Can have at most 2 decimal places.")
    return quantity.quantize(CENTS)


def _as_boolean(value):
    if not isinstance(value, bool):
        raise _Invalid("Must be true or false.")
    return value


def _as_email(value):
    email = _as_text(value, 255).lower()
    local, _, domain = email.partition("@")
    if not local or not domain or " " in email:
        raise _Invalid("Must be a valid email address.")
    return email


def _as_username(value):
    return _as_text(value, 50)


def _as_password(value):
    # Not stripped: spaces are allowed in passwords. The upper limit stops huge strings being hashed.
    if not isinstance(value, str):
        raise _Invalid("Must be a string.")
    if len(value) < 8:
        raise _Invalid("Must be at least 8 characters.")
    if len(value) > 128:
        raise _Invalid("Must be 128 characters or fewer.")
    return value


def _as_choice(value, options):
    if value not in options:
        raise _Invalid(f"Must be one of: {', '.join(options)}.")
    return value


class Body:
    """The request's JSON body, read field by field. Call check() after reading every field."""

    def __init__(self):
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValidationError({"body": "Must be a JSON object."})
        self.data = data
        self.problems = {}

    def __contains__(self, name):
        return name in self.data

    def require_any(self, *names):
        """For PATCH: at least one of these fields must be sent."""
        if not any(name in self.data for name in names):
            raise ValidationError({"body": f"Send at least one of: {', '.join(names)}."})

    def _field(self, name, parse, *args, required=True):
        value = self.data.get(name)
        if value is None:
            if required:
                self.problems[name] = "Required."
            return None
        try:
            return parse(value, *args)
        except _Invalid as problem:
            self.problems[name] = str(problem)
            return None

    def text(self, name, *, max_length, required=True, allow_empty=False):
        return self._field(name, _as_text, max_length, allow_empty, required=required)

    def id(self, name, *, required=True):
        return self._field(name, _as_id, required=required)

    def quantity(self, name, *, allow_zero=False, required=True):
        return self._field(name, _as_quantity, allow_zero, required=required)

    def boolean(self, name, *, required=True):
        return self._field(name, _as_boolean, required=required)

    def email(self, name="email", *, required=True):
        return self._field(name, _as_email, required=required)

    def username(self, name="username", *, required=True):
        return self._field(name, _as_username, required=required)

    def password(self, name="password", *, required=True):
        return self._field(name, _as_password, required=required)

    def choice(self, name, options, *, required=True):
        return self._field(name, _as_choice, options, required=required)

    def ingredient_lines(self, name="ingredients", *, required=True, max_lines=100):
        """A list of {"ingredient_id": int, "quantity": number > 0}, each ingredient at most once.

        Problems are reported per line, e.g. "ingredients[2].quantity".
        """
        value = self.data.get(name)
        if value is None:
            if required:
                self.problems[name] = "Required."
            return None
        if not isinstance(value, list):
            self.problems[name] = "Must be a list."
            return None
        if len(value) > max_lines:
            self.problems[name] = f"Can have at most {max_lines} ingredients."
            return None

        lines, seen = [], set()
        for index, line in enumerate(value):
            where = f"{name}[{index}]"
            if not isinstance(line, dict):
                self.problems[where] = 'Must be an object like {"ingredient_id": 1, "quantity": 2}.'
                continue
            clean = {}
            for key, parse, args in (("ingredient_id", _as_id, ()), ("quantity", _as_quantity, (False,))):
                if line.get(key) is None:
                    self.problems[f"{where}.{key}"] = "Required."
                    continue
                try:
                    clean[key] = parse(line[key], *args)
                except _Invalid as problem:
                    self.problems[f"{where}.{key}"] = str(problem)
            if "ingredient_id" in clean:
                if clean["ingredient_id"] in seen:
                    self.problems[f"{where}.ingredient_id"] = "This ingredient is listed more than once."
                seen.add(clean["ingredient_id"])
            if len(clean) == 2:
                lines.append(clean)
        return lines

    def check(self):
        if self.problems:
            raise ValidationError(self.problems)


# ---- query string helpers ----

def _query_int(name, default, maximum=None):
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValidationError({name: "Must be a positive whole number."})
    if value < 1:
        raise ValidationError({name: "Must be a positive whole number."})
    if maximum is not None and value > maximum:
        raise ValidationError({name: f"Must be at most {maximum}."})
    return value


def pagination():
    """(page, per_page) from ?page=&per_page=, defaulting to page 1 of 20."""
    return _query_int("page", 1), _query_int("per_page", DEFAULT_PER_PAGE, MAX_PER_PAGE)


def query_bool(name):
    raw = (request.args.get(name) or "").strip().lower()
    if raw in ("", "0", "false", "no"):
        return False
    if raw in ("1", "true", "yes"):
        return True
    raise ValidationError({name: "Must be true or false."})


def query_text(name, max_length=100):
    """Optional search text, or None if not given."""
    raw = (request.args.get(name) or "").strip()
    if len(raw) > max_length:
        raise ValidationError({name: f"Must be {max_length} characters or fewer."})
    return raw or None


def query_ids(name, max_count=50):
    """A required comma-separated list of ids, e.g. ?recipe_ids=1,4,9. Duplicates are dropped."""
    raw = (request.args.get(name) or "").strip()
    if not raw:
        raise ValidationError({name: "Required, e.g. ?recipe_ids=1,4,9."})
    ids = []
    for part in raw.split(","):
        part = part.strip()
        if not part.isdigit() or int(part) < 1:
            raise ValidationError({name: f"'{part}' is not a valid id."})
        if int(part) not in ids:
            ids.append(int(part))
    if len(ids) > max_count:
        raise ValidationError({name: f"Can have at most {max_count} ids."})
    return ids


def page_response(items, total, page, per_page):
    """The JSON shape every list endpoint returns."""
    return jsonify(
        items=items,
        page=page,
        per_page=per_page,
        total=total,
        pages=ceil(total / per_page) if total else 0,
    )
