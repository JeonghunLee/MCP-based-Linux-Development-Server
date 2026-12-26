# Pipeline Results

<br/>

!!! abstract "Pipeline Results"
    Results of the **pipelines**: at least two steps in order, such as build, flash, and test. Select a pipeline to see its Target Board and the result of each step.
    Go Back to the [Test Results](index.md) · [Pytest Results](pytest-results.md) · [What Is a Pipeline](../tools/pipeline.md)

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **Pipeline** | Several steps that run one after another by themselves |
    | **Step** | One of them, such as `build.build` or `deploy.flash` |
    | **CI, CD, CT** | Build the software, put it on the board, and test it |

!!! question "Why is this important"
    After a failed step, the pipeline has nothing useful to test any more. So the **first** failed step shows where the cause is: in the source, in the connection to the board, or in the firmware.

## Results

<br/>

<!-- result-tabs -->

!!! tip "Publish the results of a pipeline"
    Set `report = ["db-branch"]` in its TOML file, or in `pipeline_runner.toml` for all pipelines. Pipelines started from a GitHub issue need no setting.
