from csvforge import infer


def test_integer_column():
    assert infer.infer_column_type(["1", "2", "300", "-4"]) == "INTEGER"


def test_grouped_and_currency_numbers():
    assert infer.infer_column_type(["1,000", "2,500", "750"]) == "INTEGER"
    assert infer.infer_column_type(["$10.50", "$2.00", "7.25"]) == "REAL"


def test_real_column():
    assert infer.infer_column_type(["1.5", "2.0", "3.75", "10"]) == "REAL"


def test_boolean_column():
    assert infer.infer_column_type(["true", "false", "True", "FALSE"]) == "BOOLEAN"


def test_date_and_datetime_columns():
    assert infer.infer_column_type(["2024-01-15", "2024-02-20", "2023-12-31"]) == "DATE"
    assert infer.infer_column_type(
        ["2024-06-01 09:30:00", "2024-06-02 10:15:00"]
    ) == "DATETIME"


def test_mostly_numeric_with_anomalies_still_real():
    values = [f"{i}.50" for i in range(18)] + ["N/A", "unknown"]
    assert infer.infer_column_type(values) == "REAL"


def test_text_and_empty_columns():
    assert infer.infer_column_type(["alice", "bob", "carol"]) == "TEXT"
    assert infer.infer_column_type(["", "", None]) == "TEXT"


def test_convert_values():
    assert infer.convert_value("1,234", "INTEGER") == 1234
    assert infer.convert_value("$19.99", "REAL") == 19.99
    assert infer.convert_value("true", "BOOLEAN") == 1
    assert infer.convert_value("false", "BOOLEAN") == 0
    assert infer.convert_value("01/15/2024", "DATE") == "2024-01-15"
    assert infer.convert_value("", "INTEGER") is None
    assert infer.convert_value("not-a-number", "REAL") is None
    assert infer.convert_value("  padded text ", "TEXT") == "padded text"
