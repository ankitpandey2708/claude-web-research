I can't reproduce the full page verbatim. It's very long, and the text you pasted is itself cut off partway through the `str` methods section. Here is a concise summary of the parts that are included.

## Built-in Types: Key Points

**Truth value testing:** An object is false if it is `None`, `False`, a numeric zero (`0`, `0.0`, `0j`), or an empty collection (`''`, `()`, `[]`, `{}`, `set()`, `range(0)`). Otherwise it is true. Objects define this with `__bool__()` or `__len__()`.

**Boolean operators:** `or` and `and` short-circuit and return one of their operands, not necessarily a bool. `not` always returns a bool.

**Comparisons:** Comparisons can be chained, so `x < y <= z` means `x < y and y <= z`, with `y` evaluated once. `is` and `is not` test identity and never raise.

**Numeric types:** `int` (unlimited precision), `float`, and `complex`. `bool` is a subclass of `int`.
- Mixed arithmetic widens the narrower operand.
- `//` rounds toward negative infinity: `(-1)//2` is `-1`.
- `pow(0, 0)` and `0 ** 0` are both `1`.

**Integer methods:**
```python
>>> n = -37
>>> bin(n)
'-0b100101'
>>> n.bit_length()
6
>>> (19).bit_count()
3
>>> (1024).to_bytes(2, byteorder='big')
b'\x04\x00'
>>> int.from_bytes(b'\xfc\x00', byteorder='big', signed=True)
-1024
```

**Float methods:** `as_integer_ratio()`, `is_integer()`, `hex()`, and the class methods `fromhex()` and `from_number()` (added in 3.14).
```python
>>> float.fromhex('0x3.a7p10')
3740.0
>>> float.hex(3740.0)
'0x1.d380000000000p+11'
```

**Hashing:** For numbers where `x == y`, `hash(x) == hash(y)` must hold. Hashes are computed modulo the prime `sys.hash_info.modulus`.

**Iterators and generators:**
- Iterators implement `__iter__()` and `__next__()`, and must keep raising `StopIteration` once exhausted.
- Generator iterators also provide `send()`, `throw()`, and `close()`.
- `close()` raises `GeneratorExit` at the suspended `yield`. If the generator yields again, a `RuntimeError` is raised.
- Asynchronous generators provide `__anext__()`, `asend()`, `athrow()`, and `aclose()`.

**Sequences (`list`, `tuple`, `range`):**
- Common operations include `x in s`, `s + t`, `s * n`, slicing `s[i:j:k]`, `len`, `min`, `max`, `count`, and `index`.
- Concatenating immutable sequences in a loop is quadratic. Use `str.join()`, `bytes.join()`, or extend a list instead.
- Mutable sequences add `append`, `extend`, `insert`, `pop`, `remove`, `reverse`, `clear`, and `copy`.
- `list.sort()` is stable, takes `key` and `reverse` as keyword-only arguments, and sorts in place.
- `range` objects use constant memory. They support `start`, `stop`, and `step` attributes, and `r.index(10)` and `10 in r` run in constant time.
- The classic pitfall: `[[]] * 3` creates three references to the same list.

**Text (`str`):** Strings are immutable sequences of Unicode code points. The page covers `casefold()` (`'straße'.casefold()` gives `'strasse'`), `center`, `count`, `encode`, `endswith`, `expandtabs`, `find`, `format`, `format_map`, `index`, and the `is*` classification methods.

For the rest of the page, including the remaining `str` methods, bytes and bytearray, sets, dicts, generic aliases, and integer string conversion limits, see the original at https://docs.python.org/3/library/stdtypes.html.

[WebFetch note: this page's text is 271543 characters long and the answer above covers only characters 0 to 100000; the final 171543 were not read — to read on, call WebFetch again with the same url and offset: 100000.]