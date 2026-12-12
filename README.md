# ER Diagram Mutation Experiment

This project introduces semantic faults into entity relationship schemas and measures which validators detect them. It compares naive fault injection with fault injection followed by edits intended to hide the fault.

## Run the toy data

Use Python 3.10 or later. Run these commands from the project folder.

```sh
python3 -m pip install -r requirements.txt
python3 scripts/mutate_one.py data/toy/toy_school.json --fault F1_fk_flip --method naive
python3 scripts/run_experiment.py --seeds data/toy --out results/toy/results.csv --targets 1 --budgets 20
python3 scripts/analyze.py --results results/toy/results.csv --seeds data/toy --out results/toy
```

## Expected input

The two sample schemas are [toy_school.json](data/toy/toy_school.json) and [toy_shop.json](data/toy/toy_shop.json). Each JSON file contains a schema name, entities with attributes and primary keys, relationships with cardinality and foreign-key columns, and sample rows under `data`.

## Expected output

- The single schema example flips the foreign key for the `teaches` relationship. The terminal reports `fault still present (oracle): True`. V1 and V3 each detect one issue, and V2 reports zero findings.
- The toy experiment writes 18 data rows to `results/toy/results.csv`, one per mutated example. Each row records the fault, mutation method, validator results, and how much the schema and sample data changed.
- The analysis writes summary tables to `results/toy/tables/` and PNG charts to `results/toy/figures/`.
