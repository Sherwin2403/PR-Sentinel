
import ast
from pathlib import Path
from collections import defaultdict, deque


class FunctionInfo:
    """Stores information about a function in the codebase."""

    def __init__(self, name, file_path, line_number):
        self.name = name
        self.file_path = str(file_path)
        self.line_number = line_number
        self.calls = set()


class DependencyMapper:
    """Extracts function dependencies from Python source code."""

    def __init__(self):
        self.functions = {}
        self.call_graph = defaultdict(set)
        self.project_root = None

    def analyze_file(self, file_path):
        """Parse a Python file and extract its function dependencies."""

        file_path = Path(file_path)

        try:
            source_code = file_path.read_text(encoding="utf-8")
            syntax_tree = ast.parse(source_code)
        except (SyntaxError, UnicodeDecodeError, OSError) as error:
            print(f"Could not parse {file_path}: {error}")
            return

        try:
            relative_path = file_path.relative_to(
                self.project_root
            ).as_posix()
        except ValueError:
            relative_path = file_path.as_posix()

        visitor = FunctionCallVisitor(self, relative_path)
        visitor.visit(syntax_tree)

    def analyze_directory(self, directory):
        """Analyse all Python files in a project directory."""

        directory = Path(directory).resolve()
        self.project_root = directory

        self.functions.clear()
        self.call_graph.clear()

        ignored_dirs = {
            ".git",
            "__pycache__",
            ".venv",
            "venv",
            "node_modules",
        }

        for file_path in directory.rglob("*.py"):
            if any(part in ignored_dirs for part in file_path.parts):
                continue

            self.analyze_file(file_path)

        # Resolve calls only to functions found in this project.
        name_index = defaultdict(list)

        for function_id, info in self.functions.items():
            name_index[info.name].append(function_id)

        for function_id, info in self.functions.items():
            for called_name in info.calls:

                candidates = name_index.get(called_name, [])

                # Prefer a function in the same file.
                same_file = [
                    candidate
                    for candidate in candidates
                    if self.functions[candidate].file_path
                    == info.file_path
                ]

                if len(same_file) == 1:
                    self.call_graph[function_id].add(same_file[0])

                # Otherwise resolve only unambiguous project functions.
                elif len(candidates) == 1:
                    self.call_graph[function_id].add(candidates[0])

        return self.call_graph

    def get_affected_functions(self, changed_function):
        """Find all direct and indirect callers of a changed function."""

        reverse_graph = defaultdict(set)

        for caller, callees in self.call_graph.items():
            for callee in callees:
                reverse_graph[callee].add(caller)

        affected = set()
        visited = {changed_function}
        queue = deque([changed_function])

        while queue:
            current = queue.popleft()

            for caller in reverse_graph[current]:
                if caller not in visited:
                    visited.add(caller)
                    affected.add(caller)
                    queue.append(caller)

        return affected


class FunctionCallVisitor(ast.NodeVisitor):
    """Extract function definitions and function calls using AST."""

    def __init__(self, mapper, file_path):
        self.mapper = mapper
        self.file_path = file_path
        self.current_function = []

    def visit_FunctionDef(self, node):
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node):
        self._visit_function(node)

    def _visit_function(self, node):
        function_id = f"{self.file_path}::{node.name}"

        function = FunctionInfo(
            name=node.name,
            file_path=self.file_path,
            line_number=node.lineno,
        )

        self.mapper.functions[function_id] = function
        self.current_function.append(function_id)

        self.generic_visit(node)

        self.current_function.pop()

    def visit_Call(self, node):
        if self.current_function:
            if isinstance(node.func, ast.Name):
                called_name = node.func.id

            elif isinstance(node.func, ast.Attribute):
                called_name = node.func.attr

            else:
                called_name = None

            if called_name:
                caller = self.current_function[-1]
                self.mapper.functions[caller].calls.add(called_name)

        self.generic_visit(node)
