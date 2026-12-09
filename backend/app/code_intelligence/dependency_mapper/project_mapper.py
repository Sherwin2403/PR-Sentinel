from pathlib import Path
import ast
import networkx as nx


def map_python_project(project_path: str) -> nx.DiGraph:
    root = Path(project_path).resolve()
    graph = nx.DiGraph()

    module_definitions = {}
    module_imports = {}
    parsed_modules = {}

    # Parse all Python files first
    for file_path in root.rglob("*.py"):
        try:
            source = file_path.read_text(encoding="utf-8")
            tree = ast.parse(source)
        except (OSError, SyntaxError, UnicodeDecodeError):
            continue

        module = ".".join(
            file_path.relative_to(root).with_suffix("").parts
        )

        parsed_modules[module] = tree
        module_definitions[module] = {}
        module_imports[module] = {}

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    module_imports[module][alias.asname or alias.name] = (
                        f"{node.module}.{alias.name}"
                        if node.module else alias.name
                    )

            elif isinstance(node, ast.Import):
                for alias in node.names:
                    module_imports[module][alias.asname or alias.name] = (
                        alias.name
                    )

        def register(node, scope=None):
            if isinstance(node, ast.ClassDef):
                class_id = f"{module}.{node.name}"
                graph.add_node(
                    class_id,
                    type="class",
                    module=module,
                    name=node.name,
                    file=str(file_path),
                    line=node.lineno,
                )

                for child in node.body:
                    register(child, node.name)
                return

            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qualified_name = (
                    f"{scope}.{node.name}" if scope else node.name
                )
                node_id = f"{module}.{qualified_name}"

                graph.add_node(
                    node_id,
                    type="function",
                    module=module,
                    name=node.name,
                    scope=scope,
                    file=str(file_path),
                    line=node.lineno,
                )

                module_definitions[module][node.name] = node_id

                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        register(child, qualified_name)
                return

            for child in ast.iter_child_nodes(node):
                register(child, scope)

        register(tree)

    # Resolve calls after all modules and definitions are registered
    for module, tree in parsed_modules.items():
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue

            caller = module_definitions[module].get(node.name)
            if not caller:
                continue

            for child in ast.walk(node):
                if not isinstance(child, ast.Call):
                    continue

                target = None

                if isinstance(child.func, ast.Name):
                    called_name = child.func.id

                    target = module_definitions[module].get(called_name)

                    if target is None:
                        imported = module_imports[module].get(called_name)

                        if imported and "." in imported:
                            imported_module, imported_name = imported.rsplit(".", 1)
                            target = module_definitions.get(
                                imported_module, {}
                            ).get(imported_name)

                elif isinstance(child.func, ast.Attribute):
                    # Basic support for calls such as cart.total()
                    method_name = child.func.attr

                    candidates = [
                        node_id
                        for node_id, data in graph.nodes(data=True)
                        if data.get("name") == method_name
                        and data.get("type") == "function"
                    ]

                    if len(candidates) == 1:
                        target = candidates[0]

                if target and target != caller:
                    graph.add_edge(
                        caller,
                        target,
                        relationship="calls",
                        line=child.lineno,
                    )

    return graph


def get_affected_functions(graph: nx.DiGraph, changed_node: str) -> list:
    if changed_node not in graph:
        return []

    reverse_graph = graph.reverse(copy=False)
    return list(nx.descendants(reverse_graph, changed_node))
