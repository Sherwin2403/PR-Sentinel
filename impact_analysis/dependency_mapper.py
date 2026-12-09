import ast
from pathlib import Path
from collections import defaultdict

class FunctionInfo:
    """Stores information about a function in the codebase."""

    def __init__(self, name, file_path, line_number):
        self.name = name
        self.file_path = file_path
        self.line_number = line_number
        self.calls = set()


class DependencyMapper:
    """Extracts function dependencies from Python source code."""

    def __init__(self):
        self.functions = {}
        self.call_graph = defaultdict(set)

    def analyze_file(self, file_path):
        """Parse a Python file and extract its function dependencies."""

        file_path = Path(file_path)

        try:
            source_code = file_path.read_text(encoding="utf-8")
            syntax_tree = ast.parse(source_code)

            visitor = FunctionCallVisitor(self, file_path)
            visitor.visit(syntax_tree)

        except SyntaxError as error:
            print(f"Could not parse {file_path}: {error}")

    def analyze_directory(self, directory):
        """Analyse all Python files in a project directory."""

        directory = Path(directory)

        self.functions.clear()
        self.call_graph.clear()

        ignored_dirs = {
            ".git", "__pycache__", ".venv", "venv",
            "node_modules"
        }

        for file_path in directory.rglob("*.py"):
            if any(part in ignored_dirs for part in file_path.parts):
                continue

            self.analyze_file(file_path)

        # Build the dependency graph
        for function_name, function_info in self.functions.items():
            self.call_graph[function_name].update(
                function_info.calls
            )

        return self.call_graph
    
    def get_affected_functions(self, changed_function):
        """Find all direct and indirect callers of a changed function."""

        # Reverse the graph: function -> functions that call it
        reverse_graph = defaultdict(set)

        for caller, callees in self.call_graph.items():
            for callee in callees:
                reverse_graph[callee].add(caller)

        affected = set()
        visited = {changed_function}
        queue = [changed_function]

        while queue:
            current = queue.pop(0)

            for caller in reverse_graph[current]:
                if caller not in visited:
                    visited.add(caller)
                    affected.add(caller)
                    queue.append(caller)

        return affected

class FunctionCallVisitor(ast.NodeVisitor):
    """Visits Python AST nodes and records function definitions and calls."""

    def __init__(self, mapper, file_path):
        self.mapper = mapper
        self.file_path = str(file_path)
        self.current_function = []

    def visit_FunctionDef(self, node):
        function = FunctionInfo(
            name=node.name,
            file_path=self.file_path,
            line_number=node.lineno
        )

        self.mapper.functions[node.name] = function
        self.current_function.append(node.name)

        self.generic_visit(node)

        self.current_function.pop()

    def visit_AsyncFunctionDef(self, node):
        self.visit_FunctionDef(node)

    def visit_Call(self, node):
        if self.current_function:
            caller = self.current_function[-1]

            if isinstance(node.func, ast.Name):
                called_function = node.func.id
            elif isinstance(node.func, ast.Attribute):
                called_function = node.func.attr
            else:
                called_function = None

            if called_function:
                self.mapper.functions[caller].calls.add(called_function)

        self.generic_visit(node)
