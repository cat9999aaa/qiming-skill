// The Python manifest codec rejects duplicate object keys at every depth.
use serde::de::{self, Deserialize, Deserializer, MapAccess, SeqAccess, Visitor};
use serde_json::{Map, Value};
use std::fmt;

pub struct Record(pub Value);

impl<'de> Deserialize<'de> for Record {
    fn deserialize<D: Deserializer<'de>>(reader: D) -> Result<Self, D::Error> {
        reader.deserialize_any(RecordVisitor)
    }
}

struct RecordVisitor;

impl<'de> Visitor<'de> for RecordVisitor {
    type Value = Record;

    fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
        f.write_str("a JSON value")
    }

    fn visit_bool<E>(self, value: bool) -> Result<Record, E> {
        Ok(Record(value.into()))
    }
    fn visit_i64<E>(self, value: i64) -> Result<Record, E> {
        Ok(Record(value.into()))
    }
    fn visit_u64<E>(self, value: u64) -> Result<Record, E> {
        Ok(Record(value.into()))
    }
    fn visit_f64<E>(self, value: f64) -> Result<Record, E> {
        Ok(Record(value.into()))
    }
    fn visit_str<E>(self, value: &str) -> Result<Record, E> {
        Ok(Record(value.into()))
    }
    fn visit_unit<E>(self) -> Result<Record, E> {
        Ok(Record(Value::Null))
    }
    fn visit_seq<A: SeqAccess<'de>>(self, mut seq: A) -> Result<Record, A::Error> {
        let mut values = Vec::new();
        while let Some(Record(value)) = seq.next_element()? {
            values.push(value);
        }
        Ok(Record(Value::Array(values)))
    }
    fn visit_map<A: MapAccess<'de>>(self, mut map: A) -> Result<Record, A::Error> {
        let mut values = Map::new();
        while let Some((key, Record(value))) = map.next_entry::<String, Record>()? {
            if values.insert(key, value).is_some() {
                return Err(de::Error::custom("duplicate JSON key"));
            }
        }
        Ok(Record(Value::Object(values)))
    }
}

// serde_json limits differ from Python for these inputs. Never decide ownership on them.
pub fn parser_limit(error: &serde_json::Error) -> bool {
    let why = error.to_string();
    [
        "recursion limit",
        "number out of range",
        "surrogate",
        "end of hex escape",
        "unicode code point",
    ]
    .iter()
    .any(|text| why.contains(text))
}
