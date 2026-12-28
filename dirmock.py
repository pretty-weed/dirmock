import sys
import sysconfig
from collections.abc import Callable
from contextlib import ExitStack
from enum import StrEnum, auto, nonmember
from functools import reduce
from operator import or_
from os import chdir
from pathlib import Path, PurePath
from tempfile import TemporaryDirectory
from types import MappingProxyType
from typing import Self, cast
from unittest import TestCase, mock
from unittest.result import TestResult

type TreeNode = str | bytes | dict[str, TreeNode]
type FileTree = dict[str, str | bytes | FileTree]

RealPath = Path
UNSET = object()
REAL_PATH_MEMBERS = frozenset(
    [
        "read_text",
        "read_bytes",
        "exists",
        "is_file",
        "is_dir",
    ]
)


def stop_on_fail(cls: type[TestCase]) -> type[TestCase]:
    original_run: Callable[..., TestResult | None] = cls.run

    def run(self, result: TestResult | None = None):
        # Record how many failures/errors existed before this test ran
        if result:
            try:
                prev_failures = len(result.failures)
            except AttributeError:
                prev_failures = 0
            try:
                prev_errors: int = len(result.errors)
            except AttributeError:
                prev_errors = 0
            prev_issues = prev_failures + prev_errors
        else:
            prev_issues = 0

        original_run(self, result)

        # If this specific class added a new failure or error, halt the entire suite
        if result and (len(result.failures) + len(result.errors)) > prev_issues:
            result.shouldStop = True
        return result

    cls.run = run  # type: ignore[method-assign]
    return cls


def get_all_path_import_patches(redirected_path_cls) -> list:
    patches = []
    # Iterate over a copy of sys.modules values
    skipped = 0

    for mod_name, module in list(sys.modules.items()):
        if mod_name == __name__:
            continue
        # ToDo still need to filter out opcode
        if (
            module is None
            or str(module).endswith(" (built-in)>")
            or mod_name.startswith("_frozen_importlib")
            or mod_name.startswith("_pydevd_")
        ):
            skipped += 1
            continue
        if not hasattr(module, "__file__") or module.__file__ is None:
            skipped += 1
            continue
        # Some modules don't have __file__
        stdlib_dir = sysconfig.get_path("stdlib")
        if module.__file__ in [
            stdlib_dir + f"/{mod_name}.py",
            stdlib_dir + f"/{module.__name__}.py",
            stdlib_dir + f"/{module.__name__.replace('.', '/')}/__init__.py",
            stdlib_dir + f"/{module.__name__.replace('.', '/')}.py",
        ]:
            # In Python stdlib (get dynload next)
            skipped += 1
            continue

        if (
            module.__file__.startswith(stdlib_dir + f"/lib-dynload/{mod_name}")
            and module.__name__ in sys.stdlib_module_names
        ):
            # C python stdlib module
            continue

        if ".vscode-oss/extensions" in module.__file__:
            # vscode extension
            skipped += 1
            continue

        # Check if the module has a `Path` attribute pointing to the real pathlib.Path
        if getattr(module, "Path", None) is Path:
            patches.append(
                mock.patch(f"{module.__name__}.Path", redirected_path_cls)
            )
    return patches


class MockedPath:

    def __init__(self, name: Path, mocked_path: Path):
        self._name = name
        self._mocked = mocked_path


class ROUTE(StrEnum):
    NAME_PATH = "_simulated"
    TMP_PATH = "_base_dir"
    SELF = auto()
    NAME = NAME_PATH
    TMP = TMP_PATH

    def get(self, mock: "DirMock"):
        if self is self.SELF:
            return mock
        else:
            return cast(Path | None, getattr(mock, self.value))


class MEMBER(StrEnum):
    # ToDo Auto Generate this
    # Path() attributes
    NAME = auto()
    STEM = auto()
    SUFFIX = auto()
    SUFFIXES = auto()
    PARENT = auto()
    PARENTS = auto()
    PARTS = auto()
    DRIVE = auto()
    ROOT = auto()
    ANCHOR = auto()
    # Path() Constructors
    CWD = auto()
    HOME = auto()
    # Pure Path transformations
    JOINPATH = auto()
    WITH_NAME = auto()
    WITH_STEM = auto()
    WITH_SUFFIX = auto()
    WITH_SEGMENTS = auto()
    RELATIVE_TO = auto()
    IS_RELATIVE_TO = auto()
    IS_ABSOLUTE = auto()
    IS_RESERVED = auto()
    AS_POSIX = auto()
    AS_URL = auto()
    MATCH = auto()
    FULL_MATCH = auto()
    # Filesystem queries
    EXISTS = auto()
    IS_FILE = auto()
    IS_DIR = auto()
    IS_SYMLINK = auto()
    IS_MOUNT = auto()
    IS_SOCKET = auto()
    IS_FIFO = auto()
    IS_BLOCK_DEVICE = auto()
    IS_CHAR_DEVICE = auto()
    IS_JUNCTION = auto()
    SAMEFILE = auto()
    RESOLVE = auto()
    ABSOLUTE = auto()
    EXPANDUSER = auto()
    STAT = auto()
    LSTAT = auto()
    OWNER = auto()
    GROUP = auto()
    READLINK = auto()
    # Directory Traversal and find
    ITERDIR = auto()
    GLOB = auto()
    RGLOB = auto()
    WALK = auto()
    # File I/O & Filesystem modification
    OPEN = auto()
    READ_TEXT = auto()
    WRITE_TEXT = auto()
    READ_BYTES = auto()
    WRITE_BYTES = auto()
    MKDIR = auto()
    RMDIR = auto()
    TOUCH = auto()
    UNLINK = auto()
    RENAME = auto()
    REPLACE = auto()
    COPY = auto()
    COPY_INTO = auto()
    MOVE = auto()
    MOVE_INTO = auto()
    SYMLINK_TO = auto()
    HARDLINK_TO = auto()
    CHMOD = auto()
    LCHMOD = auto()

    ATTRIBUTES = nonmember(
        frozenset[str](
            {
                cast(str, NAME),
                cast(str, STEM),
                cast(str, SUFFIX),
                cast(str, SUFFIXES),
                cast(str, PARENT),
                cast(str, PARENTS),
                cast(str, PARTS),
                cast(str, DRIVE),
                cast(str, ROOT),
            }
        )
    )
    CONSTRUCTORS = nonmember(frozenset[str]({cast(str, CWD), cast(str, HOME)}))
    PATH_XFORMS = nonmember(
        frozenset(
            {
                cast(str, JOINPATH),
                cast(str, WITH_NAME),
                cast(str, WITH_STEM),
                cast(str, WITH_SUFFIX),
                cast(str, WITH_SEGMENTS),
                cast(str, RELATIVE_TO),
                cast(str, IS_RELATIVE_TO),
                cast(str, IS_ABSOLUTE),
                cast(str, IS_RESERVED),
                cast(str, AS_POSIX),
                cast(str, AS_URL),
                cast(str, MATCH),
            }
        )
    )
    FS_QUERIES = nonmember(
        frozenset(
            {
                cast(str, EXISTS),
                cast(str, IS_FILE),
                cast(str, IS_DIR),
                cast(str, IS_SYMLINK),
                cast(str, IS_MOUNT),
                cast(str, IS_SOCKET),
                cast(str, IS_FIFO),
                cast(str, IS_BLOCK_DEVICE),
                cast(str, IS_CHAR_DEVICE),
                cast(str, IS_JUNCTION),
                cast(str, SAMEFILE),
                cast(str, RESOLVE),
                cast(str, ABSOLUTE),
                cast(str, EXPANDUSER),
                cast(str, STAT),
                cast(str, LSTAT),
                cast(str, OWNER),
                cast(str, GROUP),
                cast(str, READLINK),
            }
        )
    )
    TRAVERSAL = nonmember(
        frozenset(
            {
                cast(str, ITERDIR),
                cast(str, GLOB),
                cast(str, RGLOB),
                cast(str, WALK),
            }
        )
    )
    IO = nonmember(
        frozenset(
            {
                cast(str, OPEN),
                cast(str, READ_TEXT),
                cast(str, WRITE_TEXT),
                cast(str, READ_BYTES),
                cast(str, WRITE_BYTES),
                cast(str, MKDIR),
                cast(str, RMDIR),
                cast(str, TOUCH),
                cast(str, UNLINK),
                cast(str, RENAME),
                cast(str, REPLACE),
                cast(str, COPY),
                cast(str, COPY_INTO),
                cast(str, MOVE),
                cast(str, MOVE_INTO),
                cast(str, SYMLINK_TO),
                cast(str, HARDLINK_TO),
                cast(str, CHMOD),
                cast(str, LCHMOD),
            }
        )
    )

    @classmethod
    def get_group(cls, name: str):
        if name.upper() not in [
            "ATTRIBUTES",
            "CONSTRUCTORS",
            "PATH_XFORMS",
            "FS_QUERIES",
            "TRAVERSAL",
            "IO",
        ]:
            raise KeyError(f"{name} is not a valid group")
        return cls.__dict__[name.upper()]

    GROUP_LUT = nonmember(
        MappingProxyType(
            reduce(
                or_,
                [
                    {m: (name, g) for m in cast(frozenset, g)}
                    for name, g in [
                        ("ATTRIBUTES", ATTRIBUTES),
                        ("CONSTRUCTORS", CONSTRUCTORS),
                        ("PATH_XFORMS", PATH_XFORMS),
                        ("FS_QUERIES", FS_QUERIES),
                        ("TRAVERSAL", TRAVERSAL),
                        ("IO", IO),
                    ]
                ],
            )
        )
    )


class DirMock(mock.NonCallableMock):
    # MappingProxyType makes this read-only view of dict
    _ROUTES = MappingProxyType(
        {
            MEMBER.ATTRIBUTES: ROUTE.NAME,
            MEMBER.CONSTRUCTORS: ROUTE.SELF,
            MEMBER.PATH_XFORMS: ROUTE.NAME,
            MEMBER.FS_QUERIES: ROUTE.TMP,
            MEMBER.TRAVERSAL: ROUTE.NAME,
            MEMBER.IO: ROUTE.TMP,
        }
    )

    def __init__(
        self,
        path: str | Path,
        layout: FileTree,
        relative_location: Path | None = None,
        changeCwd: bool = True,
        patch_target: str | None = None,
        base_dir: RealPath | None = None,
    ):
        stack: ExitStack = ExitStack()
        path = RealPath(path)
        # Assists type hinting
        assert path is not None
        sd = self.__dict__
        if base_dir is None:
            base_dir = RealPath(stack.enter_context(TemporaryDirectory()))
        super().__init__(spec=RealPath, wraps=base_dir)
        sd["_base_dir"] = base_dir
        sd["_path_mock"] = MockedPath(path, sd["_base_dir"])
        sd["_simulated"] = path
        sd["_stack"] = stack
        sd["_layout"] = layout
        sd["_changeCwd"] = changeCwd
        sd["_patch_target"] = patch_target
        sd["_patcher"] = None
        if relative_location is not None and path.is_absolute():
            raise TypeError(
                "relative_location must only be supplied with relative paths"
            )
        sd["_relative_location"] = relative_location

        self._mock_methods.extend(
            (
                "__eq__",
                "absolute",
                "__truediv__",
                "__getattribute__",
                "populate",
                "__str__",
                "_get_layout",
                "_redirect_path",
                "__enter__",
                "__exit__",
            )
        )

    def __dir__(self) -> list[str]:
        return sorted(set(super().__dir__() + list(object.__dir__(self))))

    def __getattr__(self, name):
        _, prop_group = MEMBER.GROUP_LUT.get(name, (None, None))
        if prop_group in self._ROUTES:
            target = self._ROUTES[prop_group].get(self)
            attr = getattr(target, name)

            # If it's a callable method, wrap it in a child MagicMock so call tracking still works
            if callable(attr):
                child_mock = mock.MagicMock(wraps=attr)
                setattr(self, name, child_mock)  # Cache it on the mock instance
                return child_mock

            # Otherwise, return the real attribute/property value from the target
            return attr

        # Fallback: methods defined here [well, technically on this and
        # NonCallableMock], then standard MagicMock behavior for any unmapped
        # attribute/method
        if name in self.__dict__:
            return self.__dict__[name]
        return super().__getattr__(name)

    def __eq__(self, other) -> bool:
        match other:
            case DirMock():
                return (
                    self.__dict__["_simulated"] == other.__dict__["_simulated"]
                )
            case str() | RealPath() | PurePath():
                try:
                    return self.__dict__["_simulated"] == RealPath(other)
                except Exception:
                    return False
        return False

    def absolute(self):
        if self.is_absolute():
            return self.__dict__["_simulated"]
        elif self._relative_location is not None:
            return self._relative_location
        raise TypeError("Relative Dirmock without relative location")

    def __truediv___(self, other: RealPath):
        layout = self._layout
        for part in Path(other).parts:
            if part not in layout:
                raise ValueError(f"{part} not in {layout}")
            layout = layout[part]
        relative_location = self._relative_location
        if relative_location is not None:
            relative_location = relative_location / other
        return DirMock(self._simulated / other, layout, relative_location)

    def __str__(self) -> str:
        relpath_segment = (
            f" relative_location='{self.__dict__['_relative_location']}'"
            if "_relative_location" in self.__dict__
            else ""
        )
        return f"<DirMock spec='Path' path='{self.__dict__['_simulated']}'{relpath_segment}>"

    @classmethod
    def populate(cls, base_dir: Path, layout: FileTree):
        assert base_dir.exists()
        for name, contents in layout.items():
            child = base_dir / name
            match contents:
                case dict():
                    child.mkdir()
                    cls.populate(child, contents)
                case bytes():
                    child.write_bytes(contents)
                case str():
                    child.write_text(contents)

    def _get_layout(self, path: Path) -> FileTree:
        out_layout = self._layout
        for part in path.relative_to(self._simulated).parts:
            out_layout = out_layout[part]
        return out_layout

    def _redirect_path(self, *pathsegments):
        requested = RealPath(*pathsegments)
        if requested == self._simulated:
            return self
        if requested.is_relative_to(self._simulated):
            requested_relative = requested.relative_to(self._simulated)
            rl = (
                (self._relative_location / requested_relative)
                if self._relative_location is not None
                else None
            )

            res = DirMock(
                requested,
                layout=self._get_layout(requested),
                relative_location=rl,
                base_dir=self._base_dir / requested_relative,
            )

            return res

        # Unrelated paths path through unmolested
        return requested

    def __enter__(self) -> Self:
        stack: ExitStack = self.__dict__["_stack"]
        path = self.__dict__["_simulated"]
        base_dir = self.__dict__["_base_dir"]
        if path.is_absolute():
            base_dir = base_dir / (path.relative_to(path.anchor))
            base_dir.mkdir(parents=True)
            self.__dict__["_base_dir"] = base_dir
        self.populate(base_dir, self.__dict__["_layout"])
        if self.__dict__["_patch_target"] is not None:
            stack.enter_context(mock.patch(self._patch_target, self._base_dir))
        if self.__dict__["_changeCwd"]:
            self.__dict__["_origCwd"] = Path.cwd()
            chdir(base_dir)
        path_mock = stack.enter_context(
            mock.patch("pathlib.Path", side_effect=self._redirect_path)
        )
        for patch in get_all_path_import_patches(path_mock):
            stack.enter_context(patch)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        # Return True to suppress exceptions, or False/None to let them propagate

        if self.__dict__["_changeCwd"]:
            chdir(self.__dict__["_origCwd"])
        res = self._stack.__exit__(exc_type, exc_val, exc_tb)

        return res
