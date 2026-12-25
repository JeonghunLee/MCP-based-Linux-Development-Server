# Pipeline Results

<br/>

!!! abstract "Pipeline Results"
    Results of the **pipelines**: at least two steps in order, such as build, flash, and test. Select a pipeline to see its Target Board and the result of each step.
    Go Back to the [Test Results](index.md) · [Pytest Results](pytest-results.md) · [What Is a Pipeline](../tools/pipeline.md)

## Results

<br/>

<!-- result-tabs -->

!!! note "Only on the website"
    The results are not on `main`, so `mkdocs serve` shows none.

!!! tip "Publish the results of a pipeline"
    Set `report = ["db-branch"]` in its TOML file, or in `pipeline_runner.toml` for all pipelines. Pipelines started from a GitHub issue need no setting.
