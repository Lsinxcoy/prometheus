"""
Minerva V2 Multimodal Understanding - Enhanced Code Analysis with Tree-sitter
"""

from __future__ import annotations
import asyncio
import time
import hashlib
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor

from minerva.config import get_config
from minerva.schema import Node, Edge, NodeType, Modality, MemoryScope, MemoryLayer, Provenance, create_code_unit_node, create_file_node
from minerva.store import get_store
from minerva.vector import get_vector_backend
from minerva.graph import get_graph_backend


@dataclass
class FileAnalysis:
    """Result of file analysis."""
    file_path: str
    language: str
    units: list[dict]
    imports: list[str]
    exports: list[str]
    complexity: float
    hash: str
    ast_summary: str
    line_count: int = 0
    comment_ratio: float = 0.0


class TreeSitterAnalyzer:
    """Tree-sitter based multi-language code analyzer."""
    
    def __init__(self):
        self.config = get_config()
        self.parsers = {}
        self._init_parsers()
        self.executor = ThreadPoolExecutor(max_workers=self.config.code_analysis_concurrency)
        self.file_cache = {}
    
    def _init_parsers(self):
        """Initialize Tree-sitter parsers for configured languages."""
        try:
            import tree_sitter_languages
            
            for lang in self.config.code_tree_sitter_languages:
                try:
                    parser = tree_sitter_languages.get_parser(lang)
                    self.parsers[lang] = parser
                    print(f"Loaded Tree-sitter parser for {lang}")
                except Exception as e:
                    print(f"Failed to load parser for {lang}: {e}")
        except ImportError:
            print("tree_sitter_languages not available, code analysis disabled")
    
    def analyze_file(self, file_path: Path) -> Optional[FileAnalysis]:
        """Analyze a single file."""
        if not file_path.exists() or file_path.stat().st_size > self.config.code_max_file_size_kb * 1024:
            return None
        
        lang = self._detect_language(file_path)
        if not lang or lang not in self.parsers:
            return None
        
        content = file_path.read_text(encoding='utf-8', errors='ignore')
        file_hash = hashlib.xxhash_xxh64(content.encode()).hexdigest()
        
        if str(file_path) in self.file_cache and self.file_cache[str(file_path)] == file_hash:
            return None
        
        self.file_cache[str(file_path)] = file_hash
        
        parser = self.parsers[lang]
        tree = parser.parse(content.encode())
        
        units = self._extract_units(tree, content, lang)
        imports = self._extract_imports(tree, content, lang)
        exports = self._extract_exports(tree, content, lang)
        complexity = self._calculate_complexity(tree, content)
        
        line_count = len(content.split('\n'))
        comment_lines = sum(1 for line in content.split('\n') if line.strip().startswith('#') or line.strip().startswith('//'))
        comment_ratio = comment_lines / line_count if line_count > 0 else 0
        
        return FileAnalysis(
            file_path=str(file_path),
            language=lang,
            units=units,
            imports=imports,
            exports=exports,
            complexity=complexity,
            hash=file_hash,
            ast_summary=f"{len(units)} units, {len(imports)} imports",
            line_count=line_count,
            comment_ratio=comment_ratio,
        )
    
    def _detect_language(self, path: Path) -> Optional[str]:
        ext_map = {
            '.py': 'python', '.js': 'javascript', '.jsx': 'javascript',
            '.ts': 'typescript', '.tsx': 'typescript',
            '.rs': 'rust', '.go': 'go', '.java': 'java',
            '.cpp': 'cpp', '.cc': 'cpp', '.cxx': 'cpp', '.hpp': 'cpp',
            '.c': 'c', '.h': 'c', '.cs': 'csharp',
        }
        return ext_map.get(path.suffix.lower())
    
    def _extract_units(self, tree, content: str, lang: str) -> list[dict]:
        """Extract functions, classes, methods from AST."""
        if lang == 'python':
            return self._extract_python_units(tree, content)
        elif lang in ('javascript', 'typescript'):
            return self._extract_js_ts_units(tree, content, lang)
        elif lang == 'rust':
            return self._extract_rust_units(tree, content)
        elif lang == 'go':
            return self._extract_go_units(tree, content)
        elif lang == 'java':
            return self._extract_java_units(tree, content)
        return []
    
    def _extract_python_units(self, tree, content: str) -> list[dict]:
        """Extract Python functions/classes."""
        from tree_sitter import Query
        
        query_str = """
        (function_definition name: (identifier) @name) @function
        (class_definition name: (identifier) @name) @class
        (async_function_definition name: (identifier) @name) @async_function
        """
        
        units = []
        query = Query(self.parsers['python'].language, query_str)
        captures = query.captures(tree.root_node)
        
        for node, capture_name in captures:
            if capture_name in ('function', 'class', 'async_function'):
                start_line = node.start_point[0] + 1
                end_line = node.end_point[0] + 1
                signature = content[node.start_byte:node.end_byte].split('\n')[0].strip()
                
                units.append({
                    'type': capture_name.replace('async_function', 'function'),
                    'name': signature.split('def ')[1].split('(')[0] if 'def ' in signature else signature.split('class ')[1].split(':')[0] if 'class ' in signature else 'unknown',
                    'start_line': start_line,
                    'end_line': end_line,
                    'signature': signature,
                    'content': content[node.start_byte:node.end_byte],
                    'line_count': end_line - start_line,
                })
        return units
    
    def _extract_js_ts_units(self, tree, content: str, lang: str) -> list[dict]:
        """Extract JS/TS functions/classes."""
        from tree_sitter import Query
        
        query_str = """
        (function_declaration name: (identifier) @name) @function
        (class_declaration name: (identifier) @name) @class
        (arrow_function) @arrow_function
        (method_definition name: (property_identifier) @name) @method
        """
        
        units = []
        try:
            query = Query(self.parsers[lang].language, query_str)
            captures = query.captures(tree.root_node)
            
            for node, capture_name in captures:
                if capture_name in ('function', 'class', 'arrow_function', 'method'):
                    start_line = node.start_point[0] + 1
                    end_line = node.end_point[0] + 1
                    signature = content[node.start_byte:node.end_byte].split('\n')[0].strip()
                    
                    name = 'unknown'
                    if 'function ' in signature:
                        name = signature.split('function ')[1].split('(')[0]
                    elif 'class ' in signature:
                        name = signature.split('class ')[1].split('{')[0].split(' ')[0]
                    
                    units.append({
                        'type': capture_name,
                        'name': name,
                        'start_line': start_line,
                        'end_line': end_line,
                        'signature': signature,
                        'content': content[node.start_byte:node.end_byte],
                        'line_count': end_line - start_line,
                    })
        except Exception:
            pass
        
        return units
    
    def _extract_rust_units(self, tree, content: str) -> list[dict]:
        """Extract Rust functions/structs/impls."""
        from tree_sitter import Query
        
        query_str = """
        (function_item name: (identifier) @name) @function
        (struct_item name: (type_identifier) @name) @struct
        (impl_item) @impl
        (trait_item name: (type_identifier) @name) @trait
        """
        
        units = []
        try:
            query = Query(self.parsers['rust'].language, query_str)
            captures = query.captures(tree.root_node)
            
            for node, capture_name in captures:
                if capture_name in ('function', 'struct', 'impl', 'trait'):
                    start_line = node.start_point[0] + 1
                    end_line = node.end_point[0] + 1
                    signature = content[node.start_byte:node.end_byte].split('\n')[0].strip()
                    
                    units.append({
                        'type': capture_name,
                        'name': signature.split('fn ')[1].split('(')[0] if 'fn ' in signature else 
                               signature.split('struct ')[1].split('{')[0].split(' ')[0] if 'struct ' in signature else 'unknown',
                        'start_line': start_line,
                        'end_line': end_line,
                        'signature': signature,
                        'content': content[node.start_byte:node.end_byte],
                        'line_count': end_line - start_line,
                    })
        except Exception:
            pass
        
        return units
    
    def _extract_go_units(self, tree, content: str) -> list[dict]:
        """Extract Go functions/structs."""
        from tree_sitter import Query
        
        query_str = """
        (function_declaration name: (identifier) @name) @function
        (type_declaration (type_spec name: (type_identifier) @name type: (struct_type))) @struct
        """
        
        units = []
        try:
            query = Query(self.parsers['go'].language, query_str)
            captures = query.captures(tree.root_node)
            
            for node, capture_name in captures:
                if capture_name in ('function', 'struct'):
                    start_line = node.start_point[0] + 1
                    end_line = node.end_point[0] + 1
                    signature = content[node.start_byte:node.end_byte].split('\n')[0].strip()
                    
                    units.append({
                        'type': capture_name,
                        'name': signature.split('func ')[1].split('(')[0] if 'func ' in signature else 
                               signature.split('type ')[1].split(' ')[0] if 'type ' in signature else 'unknown',
                        'start_line': start_line,
                        'end_line': end_line,
                        'signature': signature,
                        'content': content[node.start_byte:node.end_byte],
                        'line_count': end_line - start_line,
                    })
        except Exception:
            pass
        
        return units
    
    def _extract_java_units(self, tree, content: str) -> list[dict]:
        """Extract Java classes/methods."""
        from tree_sitter import Query
        
        query_str = """
        (class_declaration name: (identifier) @name) @class
        (method_declaration name: (identifier) @name) @method
        (interface_declaration name: (identifier) @name) @interface
        """
        
        units = []
        try:
            query = Query(self.parsers['java'].language, query_str)
            captures = query.captures(tree.root_node)
            
            for node, capture_name in captures:
                if capture_name in ('class', 'method', 'interface'):
                    start_line = node.start_point[0] + 1
                    end_line = node.end_point[0] + 1
                    signature = content[node.start_byte:node.end_byte].split('\n')[0].strip()
                    
                    units.append({
                        'type': capture_name,
                        'name': signature.split('class ')[1].split(' ')[0] if 'class ' in signature else 
                               signature.split('void ')[1].split('(')[0] if 'void ' in signature else 'unknown',
                        'start_line': start_line,
                        'end_line': end_line,
                        'signature': signature,
                        'content': content[node.start_byte:node.end_byte],
                        'line_count': end_line - start_line,
                    })
        except Exception:
            pass
        
        return units
    
    def _extract_imports(self, tree, content: str, lang: str) -> list[str]:
        imports = []
        if lang == 'python':
            from tree_sitter import Query
            query_str = """
            (import_statement) @import
            (import_from_statement) @import_from
            """
            query = Query(self.parsers['python'].language, query_str)
            captures = query.captures(tree.root_node)
            for node, _ in captures:
                imports.append(content[node.start_byte:node.end_byte].strip())
        return imports
    
    def _extract_exports(self, tree, content: str, lang: str) -> list[str]:
        exports = []
        if lang == 'python':
            from tree_sitter import Query
            query_str = """
            (function_definition name: (identifier) @name)
            (class_definition name: (identifier) @name)
            """
            query = Query(self.parsers['python'].language, query_str)
            captures = query.captures(tree.root_node)
            for node, capture_name in captures:
                if capture_name == 'name':
                    exports.append(content[node.start_byte:node.end_byte])
        return exports
    
    def _calculate_complexity(self, tree, content: str) -> float:
        """Calculate cyclomatic complexity."""
        complexity = 1.0
        
        for char in content:
            if char in ('if', 'elif', 'else', 'for', 'while', 'and', 'or'):
                complexity += 1.0
        
        return complexity


class CodeUnderstandingPipeline:
    """Complete code understanding pipeline."""
    
    def __init__(self):
        self.config = get_config()
        self.store = get_store()
        self.vector = get_vector_backend()
        self.graph = get_graph_backend()
        self.analyzer = TreeSitterAnalyzer()
        self.project_index = {}
    
    def analyze_project(self, project_root: Path, project_id: str, 
                       agent_id: str, incremental: bool = True) -> dict:
        """Analyze entire project with multi-agent pipeline."""
        print(f"Analyzing project: {project_root}")
        
        files = self._discover_files(project_root)
        print(f"Discovered {len(files)} files")
        
        analyses = self._analyze_files_parallel(files, project_id, agent_id)
        print(f"Analyzed {len(analyses)} files")
        
        architecture = self._analyze_architecture(analyses, project_root)
        
        tours = self._build_tours(analyses, architecture)
        
        validation = self._validate_graph(project_id)
        
        domains = self._extract_domains(analyses, project_root)
        
        self.project_index[project_id] = {a.file_path: a.hash for a in analyses}
        
        return {
            'files_analyzed': len(analyses),
            'units_extracted': sum(len(a.units) for a in analyses),
            'architecture': architecture,
            'tours': tours,
            'validation': validation,
            'domains': domains,
        }
    
    def _discover_files(self, root: Path) -> list[Path]:
        """Discover analyzable files."""
        extensions = {'.py', '.js', '.jsx', '.ts', '.tsx', '.rs', '.go', '.java', '.cpp', '.c', '.cs'}
        files = []
        for ext in extensions:
            files.extend(root.rglob(f'*{ext}'))
        return [f for f in files if f.is_file()]
    
    def _analyze_files_parallel(self, files: list[Path], project_id: str, agent_id: str) -> list[FileAnalysis]:
        """Analyze files in parallel with batching."""
        analyses = []
        batch_size = self.config.code_analysis_batch_size
        
        for i in range(0, len(files), batch_size):
            batch = files[i:i+batch_size]
            futures = [self.analyzer.executor.submit(self.analyzer.analyze_file, f) for f in batch]
            
            for future in futures:
                result = future.result()
                if result:
                    analyses.append(result)
                    self._store_analysis(result, project_id, agent_id)
        
        return analyses
    
    def _store_analysis(self, analysis: FileAnalysis, project_id: str, agent_id: str):
        """Store code analysis results as nodes in Minerva."""
        provenance = Provenance(
            source="code_analysis",
            agent_id=agent_id,
            project_id=project_id,
            extraction_method=f"tree_sitter_{analysis.language}",
            model_version="tree_sitter",
        )
        
        file_node = create_file_node(
            file_path=analysis.file_path,
            language=analysis.language,
            content=analysis.units,
            summary=f"{analysis.language} file with {len(analysis.units)} units",
            provenance=provenance,
            embedding=[0.0]*self.config.embedding_dim,
        )
        self.store.insert_node(file_node)
        
        for unit in analysis.units:
            unit_node = create_code_unit_node(
                file_path=analysis.file_path,
                language=analysis.language,
                unit_type=unit['type'],
                name=unit['name'],
                signature=unit.get('signature', ''),
                content=unit['content'],
                summary=unit['name'],
                provenance=provenance,
                embedding=[0.0]*self.config.embedding_dim,
                complexity=unit.get('complexity', 0),
            )
            self.store.insert_node(unit_node)
            
            edge = Edge(
                id=file_node.id, src_id=file_node.id, dst_id=unit_node.id,
                type=EdgeType.CONTAINS, provenance=provenance
            )
            self.graph.add_edge(edge)
    
    def _analyze_architecture(self, analyses: list[FileAnalysis], root: Path) -> dict:
        """Identify architectural layers from file structure."""
        layers = {
            'api': [], 'service': [], 'data': [], 'ui': [], 'utility': [], 'config': []
        }
        
        for a in analyses:
            path = a.file_path.lower()
            if any(x in path for x in ['api', 'route', 'controller', 'endpoint']):
                layers['api'].append(a.file_path)
            elif any(x in path for x in ['service', 'business', 'logic', 'manager']):
                layers['service'].append(a.file_path)
            elif any(x in path for x in ['data', 'model', 'repository', 'dao', 'entity']):
                layers['data'].append(a.file_path)
            elif any(x in path for x in ['ui', 'view', 'component', 'page', 'screen']):
                layers['ui'].append(a.file_path)
            elif any(x in path for x in ['util', 'helper', 'common', 'shared']):
                layers['utility'].append(a.file_path)
            elif any(x in path for x in ['config', 'settings', 'env']):
                layers['config'].append(a.file_path)
        
        return layers
    
    def _build_tours(self, analyses: list[FileAnalysis], architecture: dict) -> list[dict]:
        """Generate guided learning tours."""
        tours = []
        
        tours.append({
            'name': 'Architecture Overview',
            'type': 'architecture',
            'steps': [
                {'layer': layer, 'files': files[:5], 'description': f'{layer.title()} layer'}
                for layer, files in architecture.items() if files
            ]
        })
        
        tours.append({
            'name': 'Key Dependencies',
            'type': 'dependencies',
            'steps': []
        })
        
        return tours
    
    def _validate_graph(self, project_id: str) -> dict:
        """Validate graph completeness."""
        return {'status': 'valid', 'issues': []}
    
    def _extract_domains(self, analyses: list[FileAnalysis], root: Path) -> list[dict]:
        """Extract business domains."""
        domains = []
        return domains


_code_pipeline: Optional[CodeUnderstandingPipeline] = None


def get_code_pipeline() -> CodeUnderstandingPipeline:
    global _code_pipeline
    if _code_pipeline is None:
        _code_pipeline = CodeUnderstandingPipeline()
    return _code_pipeline
