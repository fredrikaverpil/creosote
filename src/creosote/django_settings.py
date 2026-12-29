import ast
from pathlib import Path

from loguru import logger
from typing_extensions import override

from creosote.models import ImportInfo, ParsedCode, UnparsableSource


def _resolve_expression(node: ast.expr, variables: dict[str, list[str]]) -> list[str]:
    """Resolve an AST expression to a list of module names.

    Handles string constants, lists, tuples, variable references, and
    binary addition operations.

    The recursion is structural on the AST of binary operations, which is
    guaranteed to terminate as it only descends into the expression tree.

    Variable lookups use the pre-populated `variables` dict, which prevents
    infinite loops for circular references (e.g., `A = B; B = A`), as the
    variable's value is returned directly instead of re-triggering resolution.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value.split(".")[0]]

    if isinstance(node, (ast.List, ast.Tuple)):
        result: list[str] = []
        for element in node.elts:
            result.extend(_resolve_expression(element, variables))
        return result

    if isinstance(node, ast.Name) and node.id in variables:
        return variables[node.id]

    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _resolve_expression(node.left, variables)
        right = _resolve_expression(node.right, variables)
        return left + right

    return []


_DJANGO_TARGET_NAMES = ("INSTALLED_APPS", "MIDDLEWARE")


class DjangoSettingsVisitor(ast.NodeVisitor):
    """Single-pass visitor to collect assignments and resolve INSTALLED_APPS/MIDDLEWARE.

    Collects all assignments in one pass, then resolves INSTALLED_APPS/MIDDLEWARE
    references after the traversal. This allows resolving forward references where
    INSTALLED_APPS uses a variable defined later in the file.
    """

    def __init__(self) -> None:
        self.variable_assignments: dict[str, list[str]] = {}
        self.target_nodes: list[ast.expr] = []
        self.variable_mutations: list[tuple[str, ast.expr]] = []

    def _is_target_setting(self, name: str) -> bool:
        """Check if a variable name is a Django setting we're tracking."""
        return name in _DJANGO_TARGET_NAMES

    @override
    def visit_Assign(self, node: ast.Assign) -> None:
        """Collect all assignments - both variables and INSTALLED_APPS/MIDDLEWARE."""
        # Track literal list/tuple assignments to variables
        if isinstance(node.value, (ast.List, ast.Tuple)):
            modules = _resolve_expression(node.value, {})
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self.variable_assignments[target.id] = modules

        # Track INSTALLED_APPS/MIDDLEWARE assignments for later resolution
        for target in node.targets:
            if (
                isinstance(target, ast.Name)
                and self._is_target_setting(target.id)
                and isinstance(node.value, (ast.List, ast.Tuple, ast.BinOp, ast.Name))
            ):
                self.target_nodes.append(node.value)

    @override
    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        """Collect augmented assignments (+=) to target settings and variables."""
        if isinstance(node.target, ast.Name):
            if self._is_target_setting(node.target.id):
                self.target_nodes.append(node.value)
            else:
                # Track mutations to regular variables for later resolution
                self.variable_mutations.append((node.target.id, node.value))

    @override
    def visit_Expr(self, node: ast.Expr) -> None:
        """Collect .append/.extend calls to INSTALLED_APPS/MIDDLEWARE and variables."""
        if isinstance(node.value, ast.Call):
            call = node.value
            if (
                isinstance(call.func, ast.Attribute)
                and isinstance(call.func.value, ast.Name)
                and call.func.attr in ("append", "extend")
            ):
                if self._is_target_setting(call.func.value.id):
                    self.target_nodes.extend(call.args)
                else:
                    # Track mutations to regular variables for later resolution
                    for arg in call.args:
                        self.variable_mutations.append((call.func.value.id, arg))

    def resolve_modules(self) -> set[str]:
        """Resolve all collected INSTALLED_APPS/MIDDLEWARE references.

        Applies mutations (augmented assignments and method calls) to variables
        before resolving target nodes, enabling proper handling of patterns like:
            APPS = ['a']
            APPS += ['b']
            INSTALLED_APPS = APPS
        """
        # Apply mutations to variable assignments
        for var_name, mutation_node in self.variable_mutations:
            if var_name in self.variable_assignments:
                additional = _resolve_expression(
                    mutation_node, self.variable_assignments
                )
                self.variable_assignments[var_name].extend(additional)

        return {
            module
            for node in self.target_nodes
            for module in _resolve_expression(node, self.variable_assignments)
        }


def parse_django_settings(settings_file: str | Path) -> ParsedCode:
    """Parse a Django settings file and extract modules from INSTALLED_APPS.

    A file that cannot be parsed is skipped with a warning, and listed as
    unparsable.
    """
    settings_path = Path(settings_file)
    if not settings_path.is_file():
        logger.warning(f"Django settings file not found: {settings_path}")
        return ParsedCode()

    logger.debug(f"Parsing Django settings file: {settings_path}")
    content = settings_path.read_text(encoding="utf-8-sig", errors="replace")
    try:
        tree = ast.parse(content, filename=str(settings_path))
    except SyntaxError as e:
        logger.warning(f"Syntax error, cannot AST-parse {settings_path}: {e}")
        return ParsedCode(
            unparsable=[UnparsableSource(str(settings_path), e.msg, e.lineno)]
        )

    visitor = DjangoSettingsVisitor()
    visitor.visit(tree)
    found_modules = sorted(visitor.resolve_modules())

    if not found_modules:
        if visitor.target_nodes:
            logger.info(
                f"Found INSTALLED_APPS/MIDDLEWARE in {settings_path} but empty."
            )
        else:
            logger.warning(
                f"Could not find INSTALLED_APPS or MIDDLEWARE in {settings_path}."
            )
    else:
        module_count = len(found_modules)
        logger.info(f"Found {module_count} Django modules in {settings_path}.")

    return ParsedCode(imports=[ImportInfo.from_module_name(m) for m in found_modules])
