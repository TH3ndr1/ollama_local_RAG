"""CLI for indexing and querying Institute documents using LlamaIndex + Ollama."""

from __future__ import annotations

from pathlib import Path
import os
import logging
import warnings
from typing import Any, Dict, Optional
from contextlib import suppress
import fnmatch
import shutil
import subprocess

import typer
from rich.console import Console
from rich.prompt import Prompt
from rich.progress import Progress, BarColumn, TimeRemainingColumn, MofNCompleteColumn

from llama_index.core import (
    StorageContext,
    VectorStoreIndex,
    load_index_from_storage,
    SimpleDirectoryReader,
    Document,
)
from llama_index.core.indices.base import BaseIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.ingestion import IngestionPipeline
from llama_index.core.settings import Settings
from llama_index.core.readers.base import BaseReader
from pptx import Presentation
try:
    from transformers import logging as TRANSFORMERS_LOG  # type: ignore
except ImportError:
    TRANSFORMERS_LOG = None  # type: ignore[assignment]
from llama_index.llms.ollama import Ollama
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.readers.file import PptxReader

console = Console()
app = typer.Typer(help="Institute RAG CLI using LlamaIndex + Ollama")


DEFAULT_SOURCE = (
    "/Users/tom/Provivo/SynologyDrive/Innocom/Institute/Documentation - QFor/Repository AS-IS"
)
DEFAULT_STORE = str(Path.cwd() / "storage")
DEFAULT_MODEL = "llama3"
DEFAULT_EMBED_MODEL = "nomic-embed-text"


def _init_models(model: str, embed_model: str) -> None:
    Settings.llm = Ollama(model=model)
    Settings.embed_model = OllamaEmbedding(model_name=embed_model)


def _convert_ppt_to_pdf(ppt_path: str) -> str | None:
    """Convert PPT/PPTX to PDF using LibreOffice (soffice) headless. Returns pdf path or None."""
    absolute_in = str(Path(ppt_path).resolve())
    out_dir = str(Path(absolute_in).parent)
    soffice = shutil.which("soffice")
    if soffice is None:
        # Try default macOS app path
        mac_path = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
        if Path(mac_path).exists():
            soffice = mac_path
        else:
            return None
    args = [
        soffice,
        "--headless",
        "--convert-to",
        "pdf",
        "--outdir",
        out_dir,
        absolute_in,
    ]
    with suppress(Exception):
        subprocess.run(args, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        candidate = str(Path(out_dir) / (Path(absolute_in).stem + ".pdf"))
        if Path(candidate).exists():
            return candidate
    return None


def _extract_pdf_text(pdf_path: str) -> str:
    """Extract text from PDF using pdfminer.six.

    We avoid importing heavy pdfminer pieces at module import time.
    """
    from pdfminer.high_level import extract_text  # type: ignore

    with suppress(Exception):
        return extract_text(pdf_path) or ""
    return ""


def _configure_quiet_logging(quiet: bool) -> None:
    if not quiet:
        return
    # suppress transformers / PIL / pptx noise
    logging.getLogger("PIL").setLevel(logging.ERROR)
    logging.getLogger("pptx").setLevel(logging.ERROR)
    logging.getLogger("transformers").setLevel(logging.ERROR)
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    logging.getLogger("pdfminer.psparser").setLevel(logging.ERROR)
    logging.getLogger("pdfminer.pdfinterp").setLevel(logging.ERROR)
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    warnings.filterwarnings(
        "ignore",
        message=".*FeatureExtractor is deprecated.*",
        category=FutureWarning,
    )
    warnings.filterwarnings(
        "ignore",
        message=".*attention mask is not set.*",
        category=UserWarning,
    )
    warnings.filterwarnings(
        "ignore",
        message=".*Palette images with Transparency.*",
        category=UserWarning,
    )
    warnings.filterwarnings(
        "ignore",
        message=".*channel dimension is ambiguous.*",
        category=UserWarning,
    )
    os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
    if TRANSFORMERS_LOG is not None:
        with suppress(Exception):
            TRANSFORMERS_LOG.set_verbosity_error()


@app.command()
def index(
    source: str = typer.Option(DEFAULT_SOURCE, help="Source directory to index"),
    store: str = typer.Option(DEFAULT_STORE, help="Directory to persist index"),
    model: str = typer.Option(DEFAULT_MODEL, help="Ollama LLM model"),
    embed_model: str = typer.Option(
        DEFAULT_EMBED_MODEL, help="Ollama embedding model"
    ),
    recursive: bool = typer.Option(True, help="Recursively read directories"),
    quiet: bool = typer.Option(True, help="Reduce noisy logs from readers"),
    include_ext: list[str] = typer.Option(
        [
            ".txt",
            ".md",
            ".pdf",
            ".docx",
            ".csv",
            ".rtf",
            ".ppt",
            ".pptx",
            ".xlsx",
            ".xls",
        ],
        help="Only index files with these extensions (repeat flag to add)",
    ),
    exclude_ext: list[str] = typer.Option(
        [
            ".png",
            ".jpg",
            ".jpeg",
            ".gif",
            ".bmp",
            ".tiff",
        ],
        help="Exclude files with these extensions (repeat flag to add)",
    ),
    progress: bool = typer.Option(True, help="Show progress while reading files"),
) -> None:
    """Build or rebuild the vector index from SOURCE and persist it to STORE."""
    _configure_quiet_logging(quiet)
    _init_models(model, embed_model)

    console.print(f"[bold]Reading from[/bold]: {source}")
    console.print(
        f"[bold]Include[/bold]: {include_ext}  [bold]Exclude[/bold]: {exclude_ext}"
    )
    class ExcelReader(BaseReader):
        """Simple Excel reader using pandas. Converts sheets to CSV-like text."""

        def load_data(
            self, file: str | Path, extra_info: Optional[Dict[str, Any]] = None, **_: Any
        ) -> list[Document]:  # pylint: disable=arguments-differ
            import pandas as pd  # type: ignore

            path = str(file)
            sheets = pd.read_excel(path, sheet_name=None)
            parts: list[str] = []
            for sheet_name, df in sheets.items():
                try:
                    text_block = df.to_csv(index=False)
                except Exception:  # pylint: disable=broad-exception-caught
                    text_block = df.astype(str).to_csv(index=False)
                parts.append(f"Sheet: {sheet_name}\n{text_block}")
            content = "\n\n".join(parts)
            return [
                Document(
                    text=content,
                    extra_info={
                        "file_name": Path(path).name,
                        "source": path,
                        "extraction": "excel-pandas",
                    },
                )
            ]

    class SafeExtractor(BaseReader):
        """Wrapper that falls back to text-only PPT/PPTX extraction when captioning fails.

        If WMF prevents image captioning, optionally convert the deck to PDF via
        LibreOffice (headless) and extract text with pdfminer as a last resort.
        """

        def __init__(self, extractor: BaseReader) -> None:
            self.extractor = extractor
            # counters for summary
            self.fallback_count = 0

        def load_data(
            self,
            file: str | Path,
            extra_info: Optional[Dict[str, Any]] = None,
            *args: Any,
            **kwargs: Any,
        ) -> list[Document]:  # pylint: disable=arguments-differ
            try:
                return self.extractor.load_data(
                    file, extra_info=extra_info, *args, **kwargs
                )
            except Exception as exc:  # pylint: disable=broad-exception-caught
                # Fallback: extract slide text only
                file_path = str(file)
                if file_path.lower().endswith((".ppt", ".pptx")):
                    try:
                        prs = Presentation(file_path)
                        texts: list[str] = []
                        for slide in prs.slides:
                            for shape in slide.shapes:
                                text_frame: Any = getattr(shape, "text_frame", None)
                                if text_frame is not None:
                                    texts.append(getattr(text_frame, "text", "") or "")
                        text_content = "\n".join(t for t in texts if t)
                        if text_content.strip():
                            if not quiet:
                                console.print(
                                    (
                                        "[yellow]Image captioning failed; using text-only for[/yellow] "
                                        f"{file_path}"
                                    )
                                )
                            self.fallback_count += 1
                            return [
                                Document(
                                    text=text_content,
                                    extra_info={
                                        "file_name": Path(file_path).name,
                                        "source": file_path,
                                        "extraction": "pptx-text-fallback",
                                    },
                                )
                            ]
                    except Exception:  # pylint: disable=broad-exception-caught
                        # try PDF fallback via soffice -> pdfminer
                        with suppress(Exception):
                            pdf_path = _convert_ppt_to_pdf(file_path)
                            if pdf_path:
                                pdf_text = _extract_pdf_text(pdf_path)
                                if pdf_text.strip():
                                    if not quiet:
                                        console.print(
                                            "[yellow]Using PDF text fallback for[/yellow] "
                                            f"{file_path}"
                                        )
                                    self.fallback_count += 1
                                    return [
                                        Document(
                                            text=pdf_text,
                                            extra_info={
                                                "file_name": Path(file_path).name,
                                                "source": file_path,
                                                "extraction": "pptx-pdf-fallback",
                                            },
                                        )
                                    ]
                if not quiet:
                    console.print(
                        "[yellow]Skipping problematic file[/yellow] "
                        f"{file_path}: {exc}"
                    )
                return []

    ppt_reader_safe = SafeExtractor(PptxReader())
    excel_reader = ExcelReader()
    file_extractor: Dict[str, BaseReader] = {
        ".ppt": ppt_reader_safe,
        ".pptx": ppt_reader_safe,
        ".xlsx": excel_reader,
        ".xls": excel_reader,
    }

    def _match_excluded(path: str) -> bool:
        patterns = [f"*{ext}" for ext in exclude_ext]
        return any(fnmatch.fnmatch(path, pat) for pat in patterns)

    files: list[str] = []
    root = Path(source)
    if recursive:
        for p in root.rglob("*"):
            if p.is_file():
                if include_ext and p.suffix.lower() not in {e.lower() for e in include_ext}:
                    continue
                if exclude_ext and _match_excluded(str(p)):
                    continue
                files.append(str(p))
    else:
        for p in root.iterdir():
            if p.is_file():
                if include_ext and p.suffix.lower() not in {e.lower() for e in include_ext}:
                    continue
                if exclude_ext and _match_excluded(str(p)):
                    continue
                files.append(str(p))

    documents: list[Document] = []
    if progress and files:
        with Progress(
            "{task.description}",
            BarColumn(),
            MofNCompleteColumn(),
            TimeRemainingColumn(),
            transient=True,
            console=console,
        ) as pbar:
            task_id = pbar.add_task("Reading files", total=len(files))
            for fpath in files:
                reader = SimpleDirectoryReader(
                    input_files=[fpath],
                    file_extractor=file_extractor,
                )
                with suppress(Exception):
                    documents.extend(reader.load_data())
                pbar.update(task_id, advance=1)
    else:
        reader = SimpleDirectoryReader(
            input_dir=source,
            recursive=recursive,
            required_exts=list(include_ext) if include_ext else None,
            exclude=[f"*{ext}" for ext in exclude_ext] if exclude_ext else None,
            file_extractor=file_extractor,
        )
        documents = reader.load_data()

    console.print(f"[bold]{len(documents)} documents loaded[/bold]")

    pipeline = IngestionPipeline(transformations=[SentenceSplitter()])
    nodes = pipeline.run(documents=documents)

    storage_path = Path(store)
    storage_path.mkdir(parents=True, exist_ok=True)
    storage_context = StorageContext.from_defaults(persist_dir=str(storage_path))

    vs_index = VectorStoreIndex(nodes, storage_context=storage_context)
    vs_index.storage_context.persist(persist_dir=str(storage_path))

    console.print(
        (
            f"[green]Indexed {len(nodes)} nodes from {len(documents)} documents "
            f"→ {storage_path}[/green]"
        )
    )
    # summary of PPTX fallbacks
    if isinstance(ppt_reader_safe, SafeExtractor) and ppt_reader_safe.fallback_count:
        console.print(
            f"[yellow]{ppt_reader_safe.fallback_count} PPT/PPTX files used text-only fallback.[/yellow]"
        )


def _load_index(store: str) -> BaseIndex:
    persist_path = Path(store)
    if not persist_path.exists() or not (persist_path / "docstore.json").exists():
        console.print(
            (
                "[red]No persisted index found in[/red] "
                f"[bold]{persist_path}[/bold]. Run the index command first, e.g.:\n"
                f"institute-rag index --source '{DEFAULT_SOURCE}' --store '{persist_path}'"
            )
        )
        raise typer.Exit(code=2)

    storage_context = StorageContext.from_defaults(persist_dir=str(persist_path))
    return load_index_from_storage(storage_context)


@app.command()
def query(
    question: str = typer.Option(..., prompt=True, help="Your question"),
    store: str = typer.Option(DEFAULT_STORE, help="Index storage directory"),
    model: str = typer.Option(DEFAULT_MODEL, help="Ollama LLM model"),
    embed_model: str = typer.Option(
        DEFAULT_EMBED_MODEL, help="Ollama embedding model"
    ),
    top_k: int = typer.Option(5, help="Number of nodes to retrieve"),
) -> None:
    """Query the persisted index."""
    _init_models(model, embed_model)
    rag_index = _load_index(store)
    qe = rag_index.as_query_engine(similarity_top_k=top_k)
    response = qe.query(question)
    console.print(f"\n[bold]Answer[/bold]:\n{response}\n")


@app.command()
def chat(
    store: str = typer.Option(DEFAULT_STORE, help="Index storage directory"),
    model: str = typer.Option(DEFAULT_MODEL, help="Ollama LLM model"),
    embed_model: str = typer.Option(
        DEFAULT_EMBED_MODEL, help="Ollama embedding model"
    ),
    top_k: int = typer.Option(5, help="Number of nodes to retrieve"),
) -> None:
    """Interactive chat loop over the persisted index."""
    _init_models(model, embed_model)
    rag_index = _load_index(store)
    chat_engine = rag_index.as_chat_engine(similarity_top_k=top_k)
    console.print("[bold]Enter 'exit' to quit.[/bold]")
    while True:
        user_input = Prompt.ask("You")
        if user_input.strip().lower() in {"exit", "quit"}:
            break
        response = chat_engine.chat(user_input)
        console.print(f"[cyan]{response}[/cyan]")


if __name__ == "__main__":
    app()
