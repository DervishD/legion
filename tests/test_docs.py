"""Test units for `docs()` function and helpers."""
import ast
from pathlib import Path

import pytest

# pyright: reportPrivateUsage=false
from legion import (
    _APIDocsCollector,
    _AttributeDocRecord,
    _ClassDocRecord,
    _FunctionDocRecord,
    _FunctionKind,
    docs,
)

from .helpers import stub_returning


def collect_docs(monkeypatch: pytest.MonkeyPatch, source: str, exported: list[str]) -> str:
    """Collect the documentation of *source*, exporting *exported*."""
    monkeypatch.setattr('legion.__all__', exported)
    collector = _APIDocsCollector()
    collector.visit(ast.parse(source))
    return collector.get_collected_docs()


@pytest.mark.parametrize(('kind', 'return_annotation', 'expected'), [
    pytest.param(
        _FunctionKind.PLAIN,
        '',
        '- `{}()`\n',
        id='plain',
    ),
    pytest.param(
        0,
        '',
        '- `{}()`\n',
        id='unknown',  # Should be exactly like the previous one, on purpose.
    ),
    pytest.param(
        _FunctionKind.PLAIN,
        'str',
        '- `{}() -> str`\n',
        id='plain_returning',
    ),
    pytest.param(
        _FunctionKind.ASYNC,
        '',
        '- `async {}()`\n',
        id='async',
    ),
    pytest.param(
        _FunctionKind.ASYNC,
        'str',
        '- `async {}() -> str`\n',
        id='async returning',
    ),
    pytest.param(
        _FunctionKind.PROPERTY,
        '',
        '- `{}` *[property]*\n',
        id='property',
    ),
    pytest.param(
        _FunctionKind.PROPERTY,
        'str',
        '- `{}: str` *[property]*\n',
        id='property_returning',
    ),
])
# pylint: disable-next=unused-variable
def test_function_record_kinds(kind: _FunctionKind, return_annotation: str, expected: str) -> None:
    """Test the signature of each function kind."""
    function_name = 'a_function_name'

    record = _FunctionDocRecord(
        kind=kind,
        name=function_name,
        type_parameters=[],
        docstring='',
        arguments=[],
        return_annotation=return_annotation,
    )

    assert record.to_markdown() == expected.format(function_name)


@pytest.mark.parametrize(('arguments', 'expected'), [
    pytest.param(
        [('first', '', '')],
        '- `{}(`\\\n    `    first`\\\n    `)`\n',
        id='bare',
    ),
    pytest.param(
        [('first', 'int', '')],
        '- `{}(`\\\n    `    first: int`\\\n    `)`\n',
        id='annotated',
    ),
    pytest.param(
        [('first', '', '1')],
        '- `{}(`\\\n    `    first = 1`\\\n    `)`\n',
        id='defaulted',
    ),
    pytest.param(
        [('first', 'int', '1')],
        '- `{}(`\\\n    `    first: int = 1`\\\n    `)`\n',
        id='annotated_and_defaulted',
    ),
    pytest.param(
        [('first', '', ''), ('/', '', ''), ('*', '', ''), ('second', '', '')],
        '- `{}(`\\\n    `    first,`\\\n    `    /,`\\\n    `    *,`\\\n    `    second`\\\n    `)`\n',
        id='separators',
    ),
    pytest.param(
        [('*args', 'str', ''), ('**kwargs', 'int', '')],
        '- `{}(`\\\n    `    *args: str,`\\\n    `    **kwargs: int`\\\n    `)`\n',
        id='variadic',
    ),
])
# pylint: disable-next=unused-variable
def test_function_record_arguments(arguments: list[tuple[str, str, str]], expected: str) -> None:
    """Test the formatting of arguments."""
    function_name = 'a_function_name'

    record = _FunctionDocRecord(
        kind=_FunctionKind.PLAIN,
        name=function_name,
        type_parameters=[],
        docstring='',
        arguments=arguments,
        return_annotation='',
    )

    assert record.to_markdown() == expected.format(function_name)


@pytest.mark.parametrize(('type_parameters', 'expected'), [
    pytest.param(
        ['T'],
        '- `{}[T]()`\n',
        id='single',
    ),
    pytest.param(
        ['T: int', '*Ts', '**P'],
        '- `{}[T: int, *Ts, **P]()`\n',
        id='several',
    ),
])
# pylint: disable-next=unused-variable
def test_function_record_type_parameters(type_parameters: list[str], expected: str) -> None:
    """Test the formatting of function type parameters."""
    function_name = 'a_function_name'

    record = _FunctionDocRecord(
        kind=_FunctionKind.PLAIN,
        name=function_name,
        type_parameters=type_parameters,
        docstring='',
        arguments=[],
        return_annotation='',
    )

    assert record.to_markdown() == expected.format(function_name)


@pytest.mark.parametrize(('docstring', 'expected'), [
    pytest.param(
        'Summary.',
        '- `{}()`\\\n'
        '    Summary.\n',
        id='single_line',
    ),
    pytest.param(
        'Wrapped\n'
        'summary.\n'
        '\n'
        'Details.',
        '- `{}()`\\\n'
        '    Wrapped summary.\n'
        '\n'
        '    Details.\n',
        id='multiline',
    ),
])
# pylint: disable-next=unused-variable
def test_function_record_docstring(docstring: str, expected: str) -> None:
    """Test the formatting of function docstrings."""
    function_name = 'a_function_name'

    record = _FunctionDocRecord(
        kind=_FunctionKind.PLAIN,
        name=function_name,
        type_parameters=[],
        docstring=docstring,
        arguments=[],
        return_annotation='',
    )

    assert record.to_markdown() == expected.format(function_name)


@pytest.mark.parametrize(('annotation', 'value', 'docstring', 'expected'), [
    pytest.param(
        '',
        '',
        '',
        '`',
        id='bare',
    ),
    pytest.param(
        'int',
        '',
        '',
        ': int`',
        id='annotated',
    ),
    pytest.param(
        '',
        '1',
        '',
        ' = 1`',
        id='valued',
    ),
    pytest.param(
        'int',
        '1',
        '',
        ': int = 1`',
        id='annotated_and_valued',
    ),
    pytest.param(
        '',
        '',
        'Wrapped\n'
        'summary.',
        '`\\\n'
        '    Wrapped summary.',
        id='documented',
    ),
    pytest.param(
        'int',
        '1',
        'Full and\n'
        'wrapped\n'
        'summary!',
        ': int = 1`\\\n'
        '    Full and wrapped summary!',
        id='complete',
    ),
])
# pylint: disable-next=unused-variable
def test_attribute_record(annotation: str, value: str, docstring: str, expected: str) -> None:
    """Test the formatting of attribute records."""
    attribute_name = 'an_attribute_name'
    record = _AttributeDocRecord(
        name=attribute_name,
        annotation=annotation,
        value=value,
        docstring=docstring,
    )

    assert record.to_markdown() == f'- `{attribute_name}{expected}\n'


@pytest.mark.parametrize(('type_parameters', 'docstring', 'expected'), [
    pytest.param(
        [],
        '',
        '`',
        id='bare',
    ),
    pytest.param(
        ['T'],
        '',
        '[T]`',
        id='generic',
    ),
    pytest.param(
        ['T', '**P'],
        '',
        '[T, **P]`',
        id='several_type_parameters',
    ),
    pytest.param(
        [],
        'Wrapped\n'
        'summary.\n'
        '\n'
        'Details.',
        '`\\\n'
        '    Wrapped summary.\n'
        '\n'
        '    Details.',
        id='documented',
    ),
])
# pylint: disable-next=unused-variable
def test_class_record_header(type_parameters: list[str], docstring: str, expected: str) -> None:
    """Test the formatting of the class record header.

    For now: name, type parameters and docstring.
    """
    class_name = 'A_ClassName'
    record = _ClassDocRecord(
        name=class_name,
        type_parameters=type_parameters,
        docstring=docstring,
    )

    assert record.to_markdown() == f'- `{class_name}{expected}\n'


@pytest.mark.parametrize(('attributes', 'methods', 'expected'), [
    pytest.param(
        [_AttributeDocRecord(
            name='AN_ATTRIBUTE',
            annotation='',
            value='42',
            docstring='An attribute.',
        )],
        [],
        '    - `AN_ATTRIBUTE = 42`\\\n'
        '        An attribute.',
        id='attribute',
    ),
    pytest.param(
        [],
        [_FunctionDocRecord(
            kind=_FunctionKind.PLAIN,
            name='a_method',
            type_parameters=[],
            docstring='A method docstring.',
            arguments=[('an_argument', '', '')],
            return_annotation='',
        )],
        '    - `a_method(`\\\n'
        '        `    an_argument`\\\n'
        '        `)`\\\n'
        '        A method docstring.',
        id='method',
    ),
    pytest.param(
        [_AttributeDocRecord(
            name='ANOTHER_ATTRIBUTE',
            annotation='',
            value='42',
            docstring='Another attribute.',
        )],
        [_FunctionDocRecord(
            kind=_FunctionKind.PLAIN,
            name='another_method',
            type_parameters=[],
            docstring='Another method docstring.',
            arguments=[('another_argument', '', '')],
            return_annotation='',
        )],
        '    - `ANOTHER_ATTRIBUTE = 42`\\\n'
        '        Another attribute.\n'
        '    - `another_method(`\\\n'
        '        `    another_argument`\\\n'
        '        `)`\\\n'
        '        Another method docstring.',
        id='attributes_go_before_methods',
    ),
])
# pylint: disable-next=unused-variable
def test_class_record_members(
    attributes: list[_AttributeDocRecord],
    methods: list[_FunctionDocRecord],
    expected: str,
) -> None:
    """Test the order and nesting of class members."""
    class_name = 'A_ClassName'
    class_docstring = 'A class docstring.'
    record = _ClassDocRecord(
        name=class_name,
        type_parameters=[],
        docstring=class_docstring,
        attributes=attributes,
        methods=methods,
    )

    assert record.to_markdown() == f'- `{class_name}`\\\n    {class_docstring}\n{expected}\n'


@pytest.mark.parametrize(('source', 'exported', 'expected'), [
    pytest.param(
        'def exported_function(): pass',
        ['exported_function'],
        '- `exported_function()`\n',
        id='exported_function',
    ),
    pytest.param(
        'def unexported_function(): pass',
        [],
        '',
        id='unexported_function',
    ),
    pytest.param(
        'class ExportedClass: pass',
        ['ExportedClass'],
        '- `ExportedClass`\n',
        id='exported_class',
    ),
    pytest.param(
        'class UnExportedClass:\n'
        '    def a_method(self): pass',
        [],
        '',
        id='unexported_class',
    ),
    pytest.param(
        'def _private_but_exported_function(): pass\n'
        'class _PrivateButExportedClass: pass',
        ['_private_but_exported_function', '_PrivateButExportedClass'],
        '',
        id='private_but_exported',
    ),
    pytest.param(
        'class ExportedClassWithMethods:\n'
        '    def public_method(self): pass\n'
        '    def _private(self): pass\n'
        '    def __dunder_method__(self): pass\n'
        '    def __init__(self): pass',
        ['ExportedClassWithMethods'],
        '- `ExportedClassWithMethods`\n    - `public_method()`\n',
        id='only_public_methods_shown',
    ),
    pytest.param(
        'def function_with_nested_items():\n'
        '    def nested_function(): pass\n'
        '    class NestedClass: pass',
        ['function_with_nested_items', 'nested_function', 'NestedClass'],
        '- `function_with_nested_items()`\n',
        id='nested_in_function',
    ),
    pytest.param(
        'class ClassWithNestedItems:\n'
        '    def a_method(self):\n'
        '        def nested_function(): pass\n'
        '\n'
        '    class NestedClass:\n'
        '        def another_method(self): pass\n',
        ['ClassWithNestedItems', 'nested_function', 'NestedClass'],
        '- `ClassWithNestedItems`\n    - `a_method()`\n',
        id='nested_in_class',
    ),
    pytest.param(
        'if condition:\n'
        '    def function_inside_if(): pass',
        ['function_inside_if'],
        '- `function_inside_if()`\n',
        id='inside_if',
    ),
    pytest.param(
        'try:\n'
        '    class ClassInsideTry: pass\n'
        'except ImportError:\n'
        '    pass',
        ['ClassInsideTry'],
        '- `ClassInsideTry`\n',
        id='inside_try',
    ),
    pytest.param(
        'class ClassWithProperty:\n'
        '    @property\n'
        '    def property_name(self): pass\n'
        '\n'
        '    @property_name.setter\n'
        '    def property_name(self, value): pass\n'
        '\n'
        '    @property_name.deleter\n'
        '    def property_name(self): pass',
        ['ClassWithProperty'],
        '- `ClassWithProperty`\n    - `property_name` *[property]*\n',
        id='property_setter_and_deleter',
    ),
    pytest.param(
        'async def exported_coroutine(): pass\n'
        'class ExportedClass:\n'
        '    async def a_method(self): pass',
        ['exported_coroutine', 'ExportedClass'],
        '- `ExportedClass`\n'
        '    - `async a_method()`\n'
        '- `async exported_coroutine()`\n',
        id='async_definitions',
    ),
])
# pylint: disable-next=unused-variable
def test_collected_definitions(
    monkeypatch: pytest.MonkeyPatch,
    source: str,
    exported: list[str],
    expected: str,
) -> None:
    """Test which definitions get documented."""
    assert collect_docs(monkeypatch, source, exported) == expected


# pylint: disable-next=unused-variable
def test_indented_docstrings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that source indentation is removed from docstrings."""
    # pylint: disable-next=too-few-public-methods,missing-class-docstring
    class ExampleExportedClass:
        EXAMPLE_ATTRIBUTE = 42

    monkeypatch.setattr('legion.ExampleExportedClass', ExampleExportedClass, raising=False)
    source = (
        'class ExampleExportedClass:\n'
        '    EXAMPLE_ATTRIBUTE = 42\n'
        '    """Attribute summary.\n'
        '\n'
        '    Attribute details.\n'
        '    """\n'
        '\n'
        '    def example_method(self):\n'
        '        """Method summary.\n'
        '\n'
        '        Method details.\n'
        '        """\n'
    )
    expected = (
        '- `ExampleExportedClass`\n'
        '    - `EXAMPLE_ATTRIBUTE = 42`\\\n'
        '        Attribute summary.\n'
        '\n'
        '        Attribute details.\n'
        '    - `example_method()`\\\n'
        '        Method summary.\n'
        '\n'
        '        Method details.\n'
    )

    assert collect_docs(monkeypatch, source, ['ExampleExportedClass']) == expected


@pytest.mark.parametrize(('source', 'expected'), [
    pytest.param(
        'first, /): pass',
        '    `    first,`\\\n'
        '    `    /',
        id='positional_only',
    ),
    pytest.param(
        'first, second): pass',
        '    `    first,`\\\n'
        '    `    second',
        id='regular',
    ),
    pytest.param(
        '*args: int): pass',
        '    `    *args: int',
        id='variadic_positional',
    ),
    pytest.param(
        '*, first): pass',
        '    `    *,`\\\n'
        '    `    first',
        id='keyword_only',
    ),
    pytest.param(
        "*, first: str = 'text', second): pass",
        '    `    *,`\\\n'
        "    `    first: str = 'text',`\\\n"
        '    `    second',
        id='keyword_only_defaults',
    ),
    pytest.param(
        '*args, first=None): pass',
        '    `    *args,`\\\n'
        '    `    first = None',
        id='keyword_only_after_variadic',
    ),
    pytest.param(
        '**kwargs: int): pass',
        '    `    **kwargs: int',
        id='variadic_keyword',
    ),
    pytest.param(
        'first, second=2, /, third=3): pass',
        '    `    first,`\\\n'
        '    `    second = 2,`\\\n'
        '    `    /,`\\\n'
        '    `    third = 3',
        id='defaults_across_separator',
    ),
])
# pylint: disable-next=unused-variable
def test_collected_arguments(monkeypatch: pytest.MonkeyPatch, source: str, expected: str) -> None:
    """Test the collection of function arguments."""
    function_name = 'a_function_name'
    assert collect_docs(monkeypatch, f'def {function_name}({source}', [function_name]) == (
         f'- `{function_name}(`\\\n'
         f'{expected}`\\\n'
         '    `)`\n'
    )


@pytest.mark.parametrize(('method', 'expected'), [
    pytest.param(
        'def method(self): pass',
        '    - `method(',
        id='self_only',
    ),
    pytest.param(
        'def method(self, first): pass',
        '    - `method(`\\\n'
        '        `    first`\\\n'
        '        `',
        id='self_removed',
    ),
    pytest.param(
        'def method(self, /, first): pass',
        '    - `method(`\\\n'
        '        `    first`\\\n'
        '        `',
        id='positional_only_self',
    ),
    pytest.param(
        'def method(self, first, /): pass',
        '    - `method(`\\\n'
        '        `    first,`\\\n'
        '        `    /`\\\n'
        '        `',
        id='positional_only_after_self',
    ),
    pytest.param(
        'def method(*args): pass',
        '    - `method(`\\\n'
        '        `    *args`\\\n'
        '        `',
        id='no_positional_parameters',
    ),
    pytest.param(
        '@classmethod\n'
        '    def method(cls, first): pass',
        '    - `method(`\\\n'
        '        `    first`\\\n'
        '        `',
        id='class_method',
    ),
    pytest.param(
        '@staticmethod\n'
        '    def method(first): pass',
        '    - `method(`\\\n'
        '        `    first`\\\n'
        '        `',
        id='static_method',
    ),
])
# pylint: disable-next=unused-variable
def test_collected_method_arguments(monkeypatch: pytest.MonkeyPatch, method: str, expected: str) -> None:
    """Test the removal of `self` and `cls` from method arguments."""
    class_name = 'ExampleClass'
    assert collect_docs(monkeypatch, f'class {class_name}:\n    {method}', [class_name]) == (
        f'- `{class_name}`\n'
        f'{expected})`\n'
    )


@pytest.mark.parametrize(('source', 'expected'), [
    pytest.param(
        'def {}[T](): pass',
        '[T]()',
        id='function',
    ),
    pytest.param(
        'def {}[T: int](): pass',
        '[T: int]()',
        id='bound',
    ),
    pytest.param(
        'def {}[T = int](): pass',
        '[T = int]()',
        id='default',
    ),
    pytest.param(
        'def {}[*Ts, **P](): pass',
        '[*Ts, **P]()',
        id='variadic',
    ),
    pytest.param(
        'class {}[T: int = bool, *Ts, **P]: pass',
        '[T: int = bool, *Ts, **P]',
        id='class',
    ),
    pytest.param(
        'class {}:\n'
        '    def method[T](self): pass',
        '`\n'
        '    - `method[T]()',
        id='method',
    ),
])
# pylint: disable-next=unused-variable
def test_collected_type_parameters(monkeypatch: pytest.MonkeyPatch, source: str, expected: str) -> None:
    """Test the collection of type parameters."""
    identifier = 'ExampleClass'
    assert collect_docs(monkeypatch, source.format(identifier), [identifier]) == f'- `{identifier}{expected}`\n'


@pytest.mark.parametrize(('source', 'expected'), [
    pytest.param(
        'from pathlib import Path\n'
        'def {}(first: Path): pass',
        '(`\\\n'
        '    `    first: pathlib.Path`\\\n'
        '    `)',
        id='annotation',
    ),
    pytest.param(
        'from pathlib import Path as Route\n'
        'def {}(first: Route): pass',
        '(`\\\n'
        '    `    first: pathlib.Path`\\\n'
        '    `)',
        id='alias',
    ),
    pytest.param(
        'if TYPE_CHECKING:\n'
        '    from collections.abc import Callable\n'
        'def {}() -> Callable: pass',
        '() -> collections.abc.Callable',
        id='type_checking_block',
    ),
    pytest.param(
        'from pathlib import Path\n'
        'def {}(first=Path.home()): pass',
        '(`\\\n'
        '    `    first = pathlib.Path.home()`\\\n'
        '    `)',
        id='default',
    ),
    pytest.param(
        'from pathlib import Path\n'
        'def {}() -> Path | None: pass',
        '() -> pathlib.Path | None',
        id='union',
    ),
    pytest.param(
        'from pathlib import Path\n'
        'from typing import Any\n'
        'def {}() -> dict[Path, list[Any]]: pass',
        '() -> dict[pathlib.Path, list[typing.Any]]',
        id='nested_subscript',
    ),
    pytest.param(
        'from pathlib import Path\n'
        'def {}[T: Path](): pass',
        '[T: pathlib.Path]()',
        id='type_parameter_bound',
    ),
    pytest.param(
        'from . import Path\n'
        'def {}(first: Path): pass',
        '(`\\\n'
        '    `    first: Path`\\\n'
        '    `)',
        id='relative_import',
    ),
    pytest.param(
        'from .pathlib import Path\n'
        'def {}(first: Path): pass',
        '(`\\\n'
        '    `    first: Path`\\\n'
        '    `)',
        id='relative_module_import',
    ),
    pytest.param(
        'from pathlib import Path\n'
        "def {}(first: 'Path' = 'Path'): pass",
        '(`\\\n'
        "    `    first: 'Path' = 'Path'`\\\n"
        '    `)',
        id='strings',
    ),
])
# pylint: disable-next=unused-variable
def test_name_qualification(monkeypatch: pytest.MonkeyPatch, source: str, expected: str) -> None:
    """Test the qualification of imported names."""
    function_name = 'a_function_name'
    assert collect_docs(monkeypatch, source.format(function_name), [function_name]) == (
        f'- `{function_name}{expected}`\n'
    )


# pylint: disable-next=unused-variable
def test_attribute_annotation_qualification(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test the qualification of imported names in attribute annotations."""
    # pylint: disable-next=too-few-public-methods,missing-class-docstring
    class ExampleClass:
        location = None

    monkeypatch.setattr('legion.ExampleClass', ExampleClass, raising=False)
    source = (
        'from pathlib import Path\n'
        '\n'
        'class ExampleClass:\n'
        '    location: Path | None = None\n'
        '    """Location."""\n'
    )
    expected = (
        '- `ExampleClass`\n'
        '    - `location: pathlib.Path | None = None`\\\n'
        '        Location.\n'
    )

    assert collect_docs(monkeypatch, source, ['ExampleClass']) == expected


@pytest.mark.parametrize(('body', 'namespace', 'expected'), [
    pytest.param(
        'ATTRIBUTE = 42\n'
        '    """An attribute."""',
        {'ATTRIBUTE': 42},
        '    - `ATTRIBUTE = 42`\\\n'
        '        An attribute.\n',
        id='assignment',
    ),
    pytest.param(
        'ATTRIBUTE: int = 42\n'
        '    """An attribute."""',
        {'ATTRIBUTE': 42},
        '    - `ATTRIBUTE: int = 42`\\\n'
        '        An attribute.\n',
        id='annotated_with_value',
    ),
    pytest.param(
        'ATTRIBUTE: int\n'
        '    """An attribute."""',
        {},
        '    - `ATTRIBUTE: int`\\\n'
        '        An attribute.\n',
        id='annotated_without_value',
    ),
    pytest.param(
        'ATTRIBUTE = 42 * 137\n'
        '    """An attribute."""',
        {'ATTRIBUTE': 5754},
        '    - `ATTRIBUTE = 5754`\\\n'
        '        An attribute.\n',
        id='runtime_value',
    ),
    pytest.param(
        'ATTRIBUTE = None\n'
        '    """An attribute."""',
        {'ATTRIBUTE': 'some contents'},
        "    - `ATTRIBUTE = 'some contents'`\\\n"
        '        An attribute.\n',
        id='runtime_value_representation',
    ),
    pytest.param(
        '_ATTRIBUTE = 42',
        {},
        '',
        id='private',
    ),
    pytest.param(
        'FIRST = SECOND = 42',
        {},
        '',
        id='chained_targets',
    ),
    pytest.param(
        'FIRST, SECOND = 42, 137',
        {},
        '',
        id='tuple_target',
    ),
])
# pylint: disable-next=unused-variable
def test_class_attributes(
    monkeypatch: pytest.MonkeyPatch,
    body: str,
    namespace: dict[str, object],
    expected: str,
) -> None:
    """Test the collection of class attributes."""
    class_name = 'ExampleClass'
    monkeypatch.setattr(f'legion.{class_name}', type(class_name, (), namespace), raising=False)

    assert collect_docs(monkeypatch, f'class {class_name}:\n    {body}', [class_name]) == (
        f'- `{class_name}`\n{expected}'
    )


@pytest.mark.parametrize('body', [
    pytest.param(
        '    other = 2\n'
        '    """Other."""',
        id='followed_by_statement',
    ),
    pytest.param(
        '',
        id='last_statement',
    ),
    pytest.param(
        '    """   """',
        id='blank_docstring',
    ),
    pytest.param(
        '    0',
        id='non_string_expression',
    ),
])
# pylint: disable-next=unused-variable
def test_class_attribute_without_docstring(monkeypatch: pytest.MonkeyPatch, body: str) -> None:
    """Test that undocumented public attributes are rejected."""
    class_name = 'ExampleClass'
    attribute_name = 'UNDOCUMENTED_ATTRIBUTE'
    monkeypatch.setattr(f'legion.{class_name}', type(class_name, (), {}), raising=False)
    source = (
        f'class {class_name}:\n'
        f'    {attribute_name} = 42\n'
        f'{body}'
    )

    with pytest.raises(ValueError, match=rf'{class_name}\.{attribute_name} has no docstring'):
        collect_docs(monkeypatch, source, [class_name])


# pylint: disable-next=unused-variable
def test_class_attributes_without_runtime_class(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that attributes are omitted for missing class objects."""
    class_name = 'ExampleClass'
    monkeypatch.delattr(f'legion.{class_name}', raising=False)
    source = f'class {class_name}:\n    ATTRIBUTE = 42'

    assert collect_docs(monkeypatch, source, [class_name]) == f'- `{class_name}`\n'


@pytest.mark.parametrize(('source', 'expected'), [
    pytest.param(
        'def {a_f}(): pass\n'
        'class {z_f}: pass',  # Uses 'z_f' on purpose.
        '- `{z_f}`\n'
        '- `{a_f}()`\n',
        id='classes_before_functions',
    ),
    pytest.param(
        'def {z_f}(): pass\n'
        'def {a_f}(): pass',
        '- `{a_f}()`\n'
        '- `{z_f}()`\n',
        id='functions_by_name',
    ),
    pytest.param(
        'class {z_c}: pass\n'
        'class {a_c}: pass',
        '- `{z_c}`\n'
        '- `{a_c}`\n',
        id='classes_in_source_order',
    ),
    pytest.param(
        'class {z_c}:\n'
        '    def {z_f}(self): pass\n'
        '    def {a_f}(self): pass',
        '- `{z_c}`\n'
        '    - `{z_f}()`\n'
        '    - `{a_f}()`\n',
        id='methods_in_source_order',
    ),
    pytest.param(
        'class {z_c}:\n'
        '    {z_f}: int\n'
        '    """First attribute, but name sorts last."""\n'
        '    {a_f}: int\n'
        '    """Last attribute, but name sorts first."""',
        '- `{z_c}`\n'
        '    - `{z_f}: int`\\\n'
        '        First attribute, but name sorts last.\n'
        '    - `{a_f}: int`\\\n'
        '        Last attribute, but name sorts first.\n',
        id='attributes_in_source_order',
    ),
    pytest.param(
        'class {z_c}:\n'
        '    def a_method(self): pass\n'
        '    ATTRIBUTE: int\n'
        '    """An attribute."""',
        '- `{z_c}`\n'
        '    - `ATTRIBUTE: int`\\\n'
        '        An attribute.\n'
        '    - `a_method()`\n',
        id='attributes_before_methods',
    ),
])
# pylint: disable-next=unused-variable
def test_ordering(monkeypatch: pytest.MonkeyPatch, source: str, expected: str) -> None:
    """Test the order of the collected documentation."""
    a_class_name = 'Alpha'     # It has to sort FIRST, alphabetically.
    z_class_name = 'Name'      # It has to sort LAST, alphabetically.
    a_function_name = 'alpha'  # It has to sort FIRST, alphabetically.
    z_function_name = 'zeeta'  # It has to sort LAST, alphabetically.
    exported = [a_class_name, a_function_name, z_class_name, z_function_name]

    monkeypatch.setattr(f'legion.{z_class_name}', type(z_class_name, (), {}), raising=False)

    data = {'a_c': a_class_name, 'a_f': a_function_name, 'z_c': z_class_name, 'z_f': z_function_name}
    assert collect_docs(monkeypatch, source.format(**data), exported) == expected.format(**data)


# pylint: disable-next=unused-variable
def test_docs() -> None:
    """Test the `docs()` function.

    The test is a bit crude, but is enough for testing the general self
    documentation generation framework. The documentation format itself
    and other behaviors will be tested in the future.

    Also the test works as a double check to make sure the documentation
    is properly up-to-date.
    """
    assert docs() == (Path(__file__).parent.parent / 'README.md').read_text(encoding='utf-8')


# pylint: disable-next=unused-variable
def test_docs_placeholders(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that `docs()` fills the module docstring placeholders."""
    docstring_template = 'Version: {}\n\nRepository: {}\n\n{}'
    version_code = '137.036'
    repository_url = 'a_repository_url'
    function_name = 'a_function_name'

    monkeypatch.setattr('legion.__doc__', docstring_template)
    monkeypatch.setattr('legion.VERSION', version_code)
    monkeypatch.setattr('legion.REPOSITORY', repository_url)
    monkeypatch.setattr('legion.__all__', [function_name])
    monkeypatch.setattr('legion.getsource', stub_returning(f'def {function_name}(): pass'))

    assert docs() == docstring_template.format(version_code, repository_url, f'- `{function_name}()`\n')


# pylint: disable-next=unused-variable
def test_docs_without_module_docstring(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that `docs()` fails if the module has no docstring."""
    monkeypatch.setattr('legion.__doc__', None)

    with pytest.raises(RuntimeError):
        docs()
