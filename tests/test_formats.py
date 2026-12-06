import io

import pytest

from insightpilot.ingest.formats import dollar_file_to_arrow, iter_dollar_records


def test_unescaped_quotes_are_kept_inside_values() -> None:
    lines = ['"1"$"VOLTAREN EMULGEL "NOVARTIS""$"Suspect"\n']
    assert list(iter_dollar_records(lines, 3)) == [["1", 'VOLTAREN EMULGEL "NOVARTIS"', "Suspect"]]


def test_record_broken_across_lines_is_rejoined() -> None:
    lines = [
        '"4482781"$"907298215"$"OXYCODONE\n',
        'HYDROCHLORIDE"$"Concomitant"\n',
        "\n",
        '"2"$"3"$"X"$"Y"\n',
    ]
    records = list(iter_dollar_records(lines, 4))
    assert records[0] == ["4482781", "907298215", "OXYCODONE\nHYDROCHLORIDE", "Concomitant"]
    assert records[1] == ["2", "3", "X", "Y"]


def test_too_many_fields_raises() -> None:
    with pytest.raises(ValueError, match="Expected 2"):
        list(iter_dollar_records(['"a"$"b"$"c"'], 2))


def test_truncated_input_raises() -> None:
    with pytest.raises(ValueError, match="Truncated"):
        list(iter_dollar_records(['"a"$"b'], 3))


def test_to_arrow_selects_columns_and_nulls_empty_strings() -> None:
    raw = b'"1"$""$"x"\r\n"2"$"b"$"y"\n'
    table = dollar_file_to_arrow(io.BytesIO(raw), ["id", "b", "c"], keep=["id", "b"], batch_rows=1)
    assert table.column_names == ["id", "b"]
    assert table.to_pylist() == [{"id": "1", "b": None}, {"id": "2", "b": "b"}]


def test_to_arrow_empty_stream() -> None:
    table = dollar_file_to_arrow(io.BytesIO(b""), ["a", "b"])
    assert table.num_rows == 0
    assert table.column_names == ["a", "b"]
