{#
  Parse Health Canada 'DD-MON-YY' dates. strptime's %y maps 00-68 to 2000-2068, which puts
  1965-1968 reports in the future; any date after `max_date` is moved back 100 years.
#}
{% macro parse_two_digit_date(column, max_date) -%}
    case
        when {{ column }} is null then null
        when strptime({{ column }}, '%d-%b-%y')::date > {{ max_date }}
            then (strptime({{ column }}, '%d-%b-%y') - interval 100 year)::date
        else strptime({{ column }}, '%d-%b-%y')::date
    end
{%- endmacro %}
