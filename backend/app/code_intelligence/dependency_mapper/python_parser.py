
import tree_sitter
import tree_sitter_python


PYTHON_LANGUAGE = tree_sitter.Language(
    tree_sitter_python.language()
)

parser = tree_sitter.Parser(PYTHON_LANGUAGE)


def parse_python_file(source_code: str):
    return parser.parse(source_code.encode("utf-8"))


def extract_code_info(source_code: str):
    tree = parse_python_file(source_code)
    definitions = []
    imports = []
    calls = []

    def visit(node, current_scope=None):
        scope = current_scope

        if node.type in ("function_definition", "class_definition"):
            name_node = node.child_by_field_name("name")

            if name_node:
                name = source_code.encode("utf-8")[
                    name_node.start_byte:name_node.end_byte
                ].decode("utf-8")

                definitions.append({
                    "type": node.type,
                    "name": name,
                    "scope": current_scope,
                    "start_line": node.start_point.row + 1,
                    "end_line": node.end_point.row + 1,
                })

                scope = name

        if node.type in ("import_statement", "import_from_statement"):
            imports.append({
                "code": source_code.encode("utf-8")[
                    node.start_byte:node.end_byte
                ].decode("utf-8"),
                "line": node.start_point.row + 1,
            })

        if node.type == "call":
            function_node = node.child_by_field_name("function")

            if function_node:
                calls.append({
                    "name": source_code.encode("utf-8")[
                        function_node.start_byte:function_node.end_byte
                    ].decode("utf-8"),
                    "scope": current_scope,
                    "line": node.start_point.row + 1,
                })

        for child in node.children:
            visit(child, scope)

    visit(tree.root_node)

    return {
        "definitions": definitions,
        "imports": imports,
        "calls": calls,
    }
