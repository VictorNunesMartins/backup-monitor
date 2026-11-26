from backup_monitor.database import initialize_db, load_history, save_records


def record(job, status, date="2026-07-12", source="/relatorios/a.csv"):
    return {
        "job_name": job,
        "status": status,
        "raw_status": status,
        "report_date": date,
        "source_file": source,
    }


def test_upsert_updates_instead_of_duplicating(tmp_path):
    db = str(tmp_path / "test.db")
    initialize_db(db)

    assert save_records([record("SRV-A", "Failed")], db) == 1
    assert save_records([record("SRV-A", "Failed")], db) == 0  # nada mudou
    assert save_records([record("SRV-A", "Success")], db) == 1

    df = load_history(db)
    assert len(df) == 1
    assert df.iloc[0]["status"] == "Success"


def test_filter_by_watch_directory(tmp_path):
    db = str(tmp_path / "test.db")
    folder_a = tmp_path / "a"
    folder_b = tmp_path / "b"
    initialize_db(db)
    save_records(
        [
            record("SRV-A", "Success", source=str(folder_a / "r.csv")),
            record("SRV-B", "Success", source=str(folder_b / "r.csv")),
        ],
        db,
    )

    df = load_history(db, watch_directory=str(folder_a))
    assert df["job_name"].tolist() == ["SRV-A"]
