"""Where a pipeline reports after its last run, besides its result folder and the Main MCP."""

from main_mcp.config import PipelineConfig, load_local_llm_config
from pipeline_runner.pipeline import PipelineReport
from pipeline_runner.results import ResultFolder
from sub_mcp.local_llm.work import describe_problems, summarize
from sub_mcp.local_llm.work_queue import ticket

LOCAL_LLM = "local-llm"


def send_reports(config: PipelineConfig, results: ResultFolder, reports: list[PipelineReport], agent: str) -> list[str]:
    """Report to the places in "report" of the pipeline, and return what happened. The result of the runs never changes."""
    if LOCAL_LLM not in config.report or not (problems := describe_problems(reports, warnings=True)):
        return []
    try:
        llm = load_local_llm_config()
        with ticket(llm, agent, f"Summarize the problems of pipeline {config.name}", "low") as job:
            summary = summarize(job, llm, problems)
            job.add("Summary", summary)
        results.add_summary(llm.model, summary)
    except Exception as exc:
        return [f"No summary by the local LLM: {exc}"]
    return [f"Summary by {llm.model} (unverified):\n{summary}"]
