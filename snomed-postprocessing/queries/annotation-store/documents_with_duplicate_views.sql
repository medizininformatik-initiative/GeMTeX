-- @param view_kind=annotation
-- @param export_id=null
-- Use view_kind=* for all kinds. A null export_id includes all exports.
-- SQLite lower(trim(...)) approximates Python strip().lower() for ASCII names
-- with ordinary surrounding spaces.
with duplicate_pairs as (
  select d.document_name
  from annotation_views as v
  join documents as d on d.id = v.document_id
  where (:view_kind = '*' or v.view_kind = :view_kind)
    and (:export_id is null or v.export_id = :export_id)
  group by d.document_name, lower(trim(v.annotator))
  having count(*) > 1
)
select distinct document_name
from duplicate_pairs
order by document_name;
