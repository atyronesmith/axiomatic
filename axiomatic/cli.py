"""CLI entry point for Axiomatic."""

import click

from . import __version__


@click.group()
@click.version_option(__version__)
def cli():
    """Distill LLM capabilities into small, deployable artifacts."""


@cli.command()
@click.argument("task")
@click.option("--source", "-s", help="Data source (e.g. GitHub org URL)")
@click.option("--output", "-o", default="data/", help="Output directory for scraped data")
@click.option("--limit", "-n", type=int, default=100, help="Max items to scrape")
def scrape(task, source, output, limit):
    """Scrape training data for a distillation task."""
    click.echo(f"Scraping data for task: {task}")
    click.echo("Not yet implemented.")


@cli.command()
@click.argument("task")
@click.option("--provider", "-p", default="openai", help="LLM provider for gold labels")
@click.option("--model", "-m", help="Model name override")
@click.option("--data-dir", default="data/", help="Input data directory")
@click.option("--output", "-o", default="data/", help="Output directory for dataset")
def label(task, provider, model, data_dir, output):
    """Generate gold labels using a large LLM."""
    click.echo(f"Generating gold labels for task: {task}")
    click.echo("Not yet implemented.")


@cli.command()
@click.argument("task")
@click.option("--base-model", "-b", default="Qwen/Qwen2.5-0.5B", help="Base model to fine-tune")
@click.option("--dataset", "-d", default="data/", help="Training dataset directory")
@click.option("--output", "-o", default="models/", help="Output directory for trained model")
@click.option("--epochs", type=int, default=3, help="Training epochs")
@click.option("--lora-rank", type=int, default=16, help="LoRA rank")
def distill(task, base_model, dataset, output, epochs, lora_rank):
    """Fine-tune a small model on gold-labeled data."""
    click.echo(f"Distilling task: {task}")
    click.echo(f"Base model: {base_model}")
    click.echo("Not yet implemented.")


@cli.command()
@click.argument("task")
@click.argument("input_file", type=click.Path(exists=True))
@click.option("--model-path", "-m", default="models/", help="Path to distilled model")
def infer(task, input_file, model_path):
    """Run inference with a distilled model."""
    click.echo(f"Running inference for task: {task}")
    click.echo("Not yet implemented.")


@cli.command(name="list")
def list_tasks():
    """List available distillation tasks."""
    click.echo("Available tasks:")
    click.echo("  readme-summarizer  — Summarize GitHub READMEs into 2-sentence descriptions")
