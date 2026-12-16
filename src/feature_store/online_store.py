
"""Python API для Online Feature Store."""

import json

def make_key(code_module, code_presentation, id_student):
    # Формируем уникальный ключ наблюдения.
    return (f"fs:v1:{code_module}:" f"{code_presentation}:{int(id_student)}")

# Атомарная проверка версии наблюдения.
# Более старое событие не должно перезаписывать признаки более поздней учебной недели.

UPSERT_SCRIPT = """
local old = redis.call('GET', KEYS[1])
local incoming = cjson.decode(ARGV[1])

if old then
    local current = cjson.decode(old)
    if tonumber(current.week) > tonumber(incoming.week) then return 0
    end
end

redis.call('SET', KEYS[1], ARGV[1])
return 1
"""


class OnlineFeatureStore:
    def __init__(self, redis_client, features):
        self.client = redis_client
        self.features = list(features)
        self.upsert = self.client.register_script(UPSERT_SCRIPT)

    def write_features(self, row):
        key = make_key(
            row["code_module"],
            row["code_presentation"],
            row["id_student"]
        )

        # Сохраняем только утверждённые входные признаки и идентификаторы.
        payload = {name: row[name] for name in self.features}
        payload["id_student"] = int(row["id_student"])
        payload["code_presentation"] = (row["code_presentation"])
        payload["feature_version"] = "v1"
        serialized = json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False
        )

        return self.upsert(keys=[key], args=[serialized])

    def get_features(
        self,
        code_module,
        code_presentation,
        id_student
    ):

        key = make_key(
            code_module,
            code_presentation,
            id_student
        )
        raw = self.client.get(key)

        if raw is None:
            raise KeyError(f"Признаки не найдены: {key}")

        payload = json.loads(raw)
        return {name: payload[name] for name in self.features}
