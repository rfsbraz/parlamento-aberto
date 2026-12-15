-- One row per CadHabilitacoes entry. The current register (XVII, and the older snapshot
-- stored as I) publishes a list; Constituinte, II and III use the older XML shape
-- (camelCase keys, a SOAP wrapper that is either one object or a list).
with raw as (
    select
        cast(cast(coalesce(json ->> '$.CadId', json ->> '$.cadId') as double) as bigint)
            as cadastro_id,
        coalesce(json -> '$.CadHabilitacoes', json -> '$.cadHabilitacoes') as hab,
        {legislature} as legislature,
        {source_file} as source_file
    from read_json_objects(
        '{data_dir}/registo_biografico/*/*/*.json',
        format = 'auto',
        filename = true
    )
),
lists as (
    select
        cadastro_id,
        legislature,
        source_file,
        case
            when hab is null or json_type(hab) = 'NULL' then null
            when json_type(hab) = 'ARRAY' then hab
            when json_type(hab) = 'OBJECT'
                and json_type(hab -> '$.pt_ar_wsgode_objectos_DadosHabilitacoes') = 'ARRAY'
                then hab -> '$.pt_ar_wsgode_objectos_DadosHabilitacoes'
            when json_type(hab) = 'OBJECT'
                and json_type(hab -> '$.pt_ar_wsgode_objectos_DadosHabilitacoes') = 'OBJECT'
                then json_array(hab -> '$.pt_ar_wsgode_objectos_DadosHabilitacoes')
            when json_type(hab) = 'OBJECT' then json_array(hab)
            else null
        end as hab_list
    from raw
)
select
    cadastro_id,
    cast(
        cast(coalesce(e ->> '$.HabId', e ->> '$.habId') as double) as bigint
    ) as qualification_id,
    coalesce(e ->> '$.HabDes', e ->> '$.habDes') as description_raw,
    cast(
        cast(coalesce(e ->> '$.HabTipoId', e ->> '$.habTipoId') as double) as integer
    ) as type_code,
    coalesce(e ->> '$.HabEstado', e ->> '$.habEstado') as status_code,
    legislature,
    source_file
from lists, unnest(from_json(hab_list, '["JSON"]')) as u(e)
where hab_list is not null
order by legislature, cadastro_id, qualification_id
