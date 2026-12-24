# Modules

The package lives in `src/queueglass/`. Module docstrings number the pipeline
phases.

| Module | Phase | Owns | Key public names |
| --- | --- | --- | --- |
| `main.py` | launcher | Combined collector + dashboard process | `main` |
| `getSlurmData.py` | 1 | SSH queries, raw backup, collector loop, replay, `queryControl.json` | `Collector`, `prime_ssh`, `ssh_run`, `fetch_fields`, `fetch_remote`, `fetch_by_ids`, `parse_sacct_text`, `parse_squeue_text`, `write_raw_backup`, `read_raw_backup`, `read_interval`, `write_interval`, `replay`, `cleanup_ssh_control` |
| `parseData.py` | 2 | Normalisation, merge/prune, `slurmData.json`, HDF5 table helpers, private cache dir | `normalise_job`, `normalise_step`, `normalise_queue_row`, `normalise_jobs`, `normalise_queue`, `attach_step_stats`, `upsert_jobs`, `merge_queue`, `prune`, `build_payload`, `apply_cycle`, `ensure_private_dir`, `read_native_hdf5_tables`, `write_native_hdf5_tables`, `write_payload`, `read_payload`, `store_stamp` |
| `aggregateData.py` | 3 | Pure aggregation, no I/O | `dimension_value`, `measure_value`, `group_by`, `histogram`, `time_series`, `summary` |
| `filterData.py` | 4 | Filter options and job filtering, pure | `filter_options`, `is_filtered`, `filter_jobs` |
| `createPanelInventory.py` | 5 | Field classification, panel inventory, panel building, `panelInventory.h5` | `panel_inventory`, `build_panel`, `panel_payload`, `build_inventory`, `write_inventory`, `read_inventory`, `refresh`, `load_or_build` |
| `formatData.py` | 6 | Formatting helpers, pure | `fmt_int`, `fmt_float`, `fmt_duration`, `fmt_memory`, `fmt_memory_range`, `fmt_time`, `fmt_value` |
| `liveDashboard.py` | 7 | NiceGUI dashboard, auth middleware, payload cache | `configure`, `run`, `dashboard_url`, `print_dashboard_url`, `auth_token`, `dashboard_page`, `main` |

## Data flow

```
ssh sacct/squeue  ->  slurmRawData.h5
                  ->  parseData.apply_cycle  ->  slurmData.json
                  ->  createPanelInventory.refresh  ->  panelInventory.h5
dashboard reads slurmData.json (+ panelInventory.h5) and renders panels
```

See [Architecture](../explanation/architecture.md) for the full cycle.
