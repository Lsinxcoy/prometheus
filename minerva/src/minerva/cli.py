"""
Minerva V2 CLI - Command line interface for memory operations
"""

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from pathlib import Path

app = typer.Typer(name="minerva", help="Minerva V2 - Enhanced Agent Memory System")
console = Console()


@app.command()
def init(data_dir: Path = typer.Option("E:/Minerva V2/data", help="Data directory")):
    """Initialize Minerva database."""
    from minerva.config import get_config
    from minerva.store import get_store
    
    config = get_config()
    config.data_dir = data_dir
    data_dir.mkdir(parents=True, exist_ok=True)
    
    store = get_store()
    console.print(f"[green]Minerva initialized at {data_dir}[/green]")


@app.command()
def stats():
    """Show database statistics."""
    from minerva.store import get_store
    
    store = get_store()
    stats = store.get_stats()
    
    table = Table(title="Minerva V2 Statistics")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="magenta")
    
    table.add_row("Total Nodes", str(stats.get('total_nodes', 0)))
    table.add_row("Total Edges", str(stats.get('total_edges', 0)))
    
    nodes_by_layer = stats.get('nodes_by_layer', {})
    for layer, count in nodes_by_layer.items():
        table.add_row(f"  {layer.title()} Layer", str(count))
    
    nodes_by_scope = stats.get('nodes_by_scope', {})
    for scope, count in nodes_by_scope.items():
        table.add_row(f"  {scope.title()} Scope", str(count))
    
    console.print(table)


@app.command()
def consolidate():
    """Run consolidation cycle."""
    from minerva.lifecycle import get_consolidation
    
    consolidation = get_consolidation()
    consolidation.run_consolidation_cycle()
    console.print("[green]Consolidation complete[/green]")


@app.command()
def dream():
    """Run dream cycle."""
    import asyncio
    from minerva.lifecycle import get_dream_cycle
    
    dream_cycle = get_dream_cycle()
    asyncio.run(dream_cycle.run())
    console.print("[green]Dream cycle complete[/green]")


@app.command()
def search(
    query: str = typer.Argument(help="Search query"),
    k: int = typer.Option(10, help="Number of results"),
    vector_only: bool = typer.Option(False, "--vector", help="Vector search only"),
    fts_only: bool = typer.Option(False, "--fts", help="FTS search only"),
):
    """Search memories."""
    from minerva.store import get_store
    from minerva.hybrid_search import get_hybrid_search
    
    store = get_store()
    
    if vector_only:
        results = store.search_vectors([0.0] * 1024, k)
        console.print(f"Vector search returned {len(results)} results")
    elif fts_only:
        results = store.search_fts(query, k)
        for node_id, score, summary in results:
            console.print(f"  {node_id.hex()[:8]}... score={score:.3f} {summary[:50]}")
    else:
        hybrid = get_hybrid_search()
        results = hybrid.search(query, [0.0] * 1024, k)
        for result in results:
            console.print(f"  [{result.rank}] {result.node.id.hex()[:8]}... score={result.score:.3f}")


@app.command()
def graph_info():
    """Show graph statistics."""
    from minerva.graph import get_graph_backend
    
    graph = get_graph_backend()
    communities = graph.detect_communities()
    
    console.print(f"Detected {len(set(communities.values()))} communities")
    console.print(f"Total nodes in graph: {len(communities)}")


@app.command()
def projects():
    """List analyzed projects."""
    from minerva.understanding import get_code_pipeline
    
    pipeline = get_code_pipeline()
    projects = pipeline.project_index.keys()
    
    for project in projects:
        console.print(f"  - {project}")


def main():
    """Entry point that handles async properly."""
    import asyncio
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    if loop.is_running():
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            future = pool.submit(lambda: asyncio.run(app()))
            future.result()
    else:
        loop.run_until_complete(asyncio.coroutine(app)())


if __name__ == "__main__":
    main()
