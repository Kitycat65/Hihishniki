"""A single local generic-password item via macOS SecItem, without a CLI or a key file."""
from contextlib import ExitStack, contextmanager
import ctypes as c
import sys


class KeychainError(Exception):
    """Report only an OS status, never the item value."""


_SERVICE = "Хихишники · Qwen ТУСУРа (08)"
_NOT_FOUND = -25300
_DUPLICATE = -25299
Ptr = c.c_void_p


def _function(library, name, result, *arguments):
    func = getattr(library, name)
    func.argtypes = arguments
    func.restype = result
    return func


class MacKeychain:
    def __init__(self, base: str):
        self._account = "picker-tusur@" + base
        if sys.platform != "darwin":
            raise KeychainError("Связка ключей доступна только на Mac.")
        try:
            cf = c.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
            sec = c.CDLL("/System/Library/Frameworks/Security.framework/Security")
            self._symbols = {n: Ptr.in_dll(sec, "kSec" + n) for n in
                             ("Class", "ClassGenericPassword", "AttrService", "AttrAccount",
                              "ValueData", "ReturnData", "MatchLimit", "MatchLimitOne")}
            self._true = Ptr.in_dll(cf, "kCFBooleanTrue")
            self._release = _function(cf, "CFRelease", None, Ptr)
            self._string = _function(cf, "CFStringCreateWithCString", Ptr, Ptr, c.c_char_p, c.c_uint32)
            self._data = _function(cf, "CFDataCreate", Ptr, Ptr, c.c_char_p, c.c_long)
            self._length = _function(cf, "CFDataGetLength", c.c_long, Ptr)
            self._bytes = _function(cf, "CFDataGetBytePtr", Ptr, Ptr)
            self._dict = _function(cf, "CFDictionaryCreate", Ptr, Ptr, c.POINTER(Ptr),
                                   c.POINTER(Ptr), c.c_long, Ptr, Ptr)
            self._find = _function(sec, "SecItemCopyMatching", c.c_int32, Ptr, c.POINTER(Ptr))
            self._add = _function(sec, "SecItemAdd", c.c_int32, Ptr, c.POINTER(Ptr))
            self._update = _function(sec, "SecItemUpdate", c.c_int32, Ptr, Ptr)
            self._delete = _function(sec, "SecItemDelete", c.c_int32, Ptr)
        except (OSError, ValueError, AttributeError):
            raise KeychainError("Не удалось подключиться к связке ключей macOS.") from None

    @contextmanager
    def _query(self, *, read=False, value=None, attributes_only=False):
        # Borrow the constant symbols. Own the data, strings and dictionary through the call.
        with ExitStack() as stack:
            def own(ref):
                if not ref:
                    raise KeychainError("Не удалось подготовить запись в связке ключей.")
                stack.callback(self._release, ref)
                return ref

            attrs = {}
            if not attributes_only:
                attrs["Class"] = self._symbols["ClassGenericPassword"]
                for name, text in (("AttrService", _SERVICE), ("AttrAccount", self._account)):
                    attrs[name] = own(self._string(None, text.encode(), 0x08000100))  # UTF-8
            if read:
                attrs.update(ReturnData=self._true, MatchLimit=self._symbols["MatchLimitOne"])
            if value is not None:
                attrs["ValueData"] = own(self._data(None, value, len(value)))
            size = len(attrs)
            keys = (Ptr * size)(*(self._symbols[k] for k in attrs))
            values = (Ptr * size)(*attrs.values())
            yield own(self._dict(None, keys, values, size, None, None))

    @staticmethod
    def _check(status):
        if status:
            raise KeychainError(f"Связка ключей macOS недоступна (код {status}).")

    def get(self):
        result = Ptr()
        with self._query(read=True) as query:
            status = self._find(query, c.byref(result))
        if status == _NOT_FOUND:
            return None
        self._check(status)
        if not result.value:
            raise KeychainError("Не удалось прочитать запись в связке ключей.")
        try:
            size = self._length(result)
            if not 0 < size <= 16384:
                raise KeychainError("Проверьте запись ключа через запуск 10.")
            return c.string_at(self._bytes(result), size)
        finally:
            self._release(result)

    def save(self, value: bytes):
        if not 0 < len(value) <= 16384:
            raise KeychainError("Неверная длина записи.")
        with self._query(value=value) as item:
            status = self._add(item, None)
        if status == _DUPLICATE:
            with self._query() as query, self._query(value=value, attributes_only=True) as data:
                status = self._update(query, data)
        self._check(status)

    def forget(self):
        with self._query() as query:
            status = self._delete(query)
        if status == _NOT_FOUND:
            return False
        self._check(status)
        return True
