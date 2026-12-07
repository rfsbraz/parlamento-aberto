-- One row per academic qualification declared in a stored RegistoBiografico register.
-- description is HabDes without leading or trailing spaces; description_raw is the
-- published text. type_code and status_code stay as published: the AR does not document them.
select
    cadastro_id,
    legislature as biography_legislature,
    qualification_id,
    trim(description_raw) as description,
    description_raw,
    type_code,
    status_code
from stg_registo_biografico__qualifications
order by biography_legislature, cadastro_id, qualification_id
