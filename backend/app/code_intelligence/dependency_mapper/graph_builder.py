
import networkx as nx


def build_dependency_graph(code_info: dict) -> nx.DiGraph:
    """
    Build a directed dependency graph from parsed Python code.

    Nodes represent functions and classes.
    Edges represent function calls where the target
    can be resolved to a known definition.
    """

    graph = nx.DiGraph()

    definitions = code_info["definitions"]
    calls = code_info["calls"]

    # Add function and class nodes
    for item in definitions:
        name = item["name"]
        scope = item["scope"]

        node_id = f"{scope}.{name}" if scope else name

        graph.add_node(
            node_id,
            type=item["type"],
            name=name,
            scope=scope,
            start_line=item["start_line"],
            end_line=item["end_line"],
        )

    # Resolve function calls against known definitions
    function_nodes = [
        node for node, data in graph.nodes(data=True)
        if data["type"] == "function_definition"
    ]

    for call in calls:
        called_name = call["name"]
        caller_scope = call["scope"]

        caller = next(
            (
                node for node, data in graph.nodes(data=True)
                if data["name"] == caller_scope
                and data["type"] == "function_definition"
            ),
            None,
        )

        if caller is None:
            continue

        # Match direct calls to known functions.
        candidates = [
            node for node in function_nodes
            if graph.nodes[node]["name"] == called_name
        ]

        # Qualified calls such as math.ceil are not
        # resolved as local functions by this basic mapper.
        if "." not in called_name and candidates:
            graph.add_edge(
                caller,
                candidates[0],
                relationship="calls",
                line=call["line"],
            )

    return graph


def get_dependency_report(graph: nx.DiGraph) -> dict:
    return {
        "nodes": list(graph.nodes(data=True)),
        "edges": list(graph.edges(data=True)),
        "node_count": graph.number_of_nodes(),
        "edge_count": graph.number_of_edges(),
    }
