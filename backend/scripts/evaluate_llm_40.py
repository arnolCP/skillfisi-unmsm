import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Set, Tuple

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.llm_service import LLMAdapterService  # noqa: E402
from services.quality_metrics import (  # noqa: E402
    MINIMUM_PRECISION,
    MINIMUM_RECALL,
    calculate_precision,
    calculate_recall,
)

SYNONYM_MAP: Dict[str, str] = {
    "py": "python",
    "python3": "python",
    "python 3": "python",
    "js": "javascript",
    "ts": "typescript",
    "cpp": "c++",
    "csharp": "c#",
    "golang": "go",
    "postgres": "postgresql",
    "postgresql": "postgresql",
    "mongo": "mongodb",
    "nextjs": "next.js",
    "next": "next.js",
    "reactjs": "react",
    "react.js": "react",
    "vuejs": "vue.js",
    "vue": "vue.js",
    "nodejs": "node.js",
    "node": "node.js",
    "expressjs": "express",
    "tailwind": "tailwind css",
    "sklearn": "scikit-learn",
    "scikit learn": "scikit-learn",
    "k8s": "kubernetes",
    "gcp": "google cloud",
    "amazon web services": "aws",
    "firebase auth": "firebase authentication",
    "java 17": "java",
    "java 21": "java",
    "asp.net": "c#",
    "asp.net core": "c#",
    "oracle database": "oracle",
    "docker compose": "docker",
}


def normalize_tech(label: str) -> str:
    cleaned = " ".join(label.strip().lower().split())
    return SYNONYM_MAP.get(cleaned, cleaned)


def normalize_set(labels: Iterable[str]) -> Set[str]:
    return {normalize_tech(item) for item in labels if item and item.strip()}


def compute_f1(precision: float, recall: float) -> float:
    if (precision + recall) == 0:
        return 0.0
    return (2 * precision * recall) / (precision + recall)


def evaluate_case(predicted_raw: List[str], expected_raw: List[str]) -> Tuple[int, int, int, float, float, float]:
    predicted = normalize_set(predicted_raw)
    expected = normalize_set(expected_raw)

    tp = len(predicted & expected)
    fp = len(predicted - expected)
    fn = len(expected - predicted)

    precision = calculate_precision(tp, fp) if (tp + fp) > 0 else 0.0
    recall = calculate_recall(tp, fn) if (tp + fn) > 0 else 0.0
    f1 = compute_f1(precision, recall)
    return tp, fp, fn, precision, recall, f1


def render_markdown_report(
    rows: List[Dict[str, object]],
    mode_used: str,
    model_name: str,
    total_tp: int,
    total_fp: int,
    total_fn: int,
    global_precision: float,
    global_recall: float,
    global_f1: float,
    cache_metrics: Dict[str, object],
) -> str:
    passed = global_precision >= MINIMUM_PRECISION and global_recall >= MINIMUM_RECALL
    verdict = "APROBADO (Cumple umbrales PE2)" if passed else "REQUIERE CALIBRACIÓN"
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    lines = [
        "# Evaluación Experimental del Motor IA — 40 Proyectos FISI (Paquete 4.2)",
        "",
        f"- **Fecha de ejecución:** {timestamp}",
        f"- **Modo de inferencia:** `{mode_used}` (`{model_name}`)",
        f"- **Total de proyectos evaluados:** {len(rows)}",
        f"- **Veredicto PE2:** **{verdict}**",
        "",
        "## 1. Resumen Global de Métricas",
        "",
        "| Indicador | Valor Obtenido | Umbral Obligatorio PE2 | Estado |",
        "| --- | ---: | ---: | --- |",
        f"| Verdaderos Positivos (TP) | {total_tp} | — | — |",
        f"| Falsos Positivos (FP) | {total_fp} | — | — |",
        f"| Falsos Negativos (FN) | {total_fn} | — | — |",
        f"| **Precisión Global** | **{global_precision * 100:.2f}%** | ≥ {MINIMUM_PRECISION * 100:.1f}% | {'CUMPLE' if global_precision >= MINIMUM_PRECISION else 'NO CUMPLE'} |",
        f"| **Recall Global** | **{global_recall * 100:.2f}%** | ≥ {MINIMUM_RECALL * 100:.1f}% | {'CUMPLE' if global_recall >= MINIMUM_RECALL else 'NO CUMPLE'} |",
        f"| **F1-Score Global** | **{global_f1 * 100:.2f}%** | — | Informativo |",
        "",
        "## 2. Verificación de Caché SHA-256 y Control de Tokens",
        "",
        f"- **Entradas almacenadas en caché:** {cache_metrics['cache_size']}",
        f"- **Solicitudes totales:** {cache_metrics['total_requests']}",
        f"- **Cache Hits / Misses:** {cache_metrics['hits']} hits / {cache_metrics['misses']} misses",
        f"- **Tasa de acierto en segunda pasada:** {cache_metrics['hit_ratio_percent']}%",
        "",
        "## 3. Resultados Detallados por Proyecto (`PRJ-01` a `PRJ-40`)",
        "",
        "| ID | Proyecto | Curso | TP | FP | FN | Precisión | Recall | F1-Score |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for row in rows:
        lines.append(
            f"| {row['project_id']} | {row['title']} | {row['course_name']} | "
            f"{row['tp']} | {row['fp']} | {row['fn']} | "
            f"{row['precision'] * 100:.1f}% | {row['recall'] * 100:.1f}% | {row['f1'] * 100:.1f}% |"
        )

    lines.append("")
    return "\n".join(lines)


def call_gemini_with_backoff(service: LLMAdapterService, safe_text: str, project_id: str):
    models_to_try = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
    for attempt in range(1, 7):
        service.model = models_to_try[(attempt - 1) % len(models_to_try)]
        try:
            return service._call_gemini(safe_text)
        except Exception as exc:
            msg = str(exc)
            if any(k in msg for k in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED")) and attempt < 6:
                wait_s = 12 * attempt
                print(f"  [Espera cuota/demanda {project_id}] Reintentando en {wait_s}s con {models_to_try[attempt % len(models_to_try)]}...")
                time.sleep(wait_s)
            else:
                raise


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluación IA de 40 proyectos FISI (Fase 4.2).")
    parser.add_argument("--dataset", default=str(ROOT_DIR / "tests" / "golden_dataset.json"))
    parser.add_argument("--report", default=str(ROOT_DIR / "docs" / "eval-ia-40-proyectos.md"))
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--mode", choices=["auto", "gemini", "local"], default="auto")
    parser.add_argument("--checkpoint", default=str(ROOT_DIR / "tmp_gemini_eval_checkpoint.json"))
    args = parser.parse_args()

    cases = json.loads(Path(args.dataset).read_text(encoding="utf-8"))[: args.limit]
    service = LLMAdapterService()

    if args.mode == "gemini" and not service.api_key.strip():
        print("ERROR: --mode gemini requiere configurar LLM_API_KEY.")
        return 2

    if args.mode == "local":
        service.api_key = ""

    effective_mode = "gemini-live" if service.api_key.strip() else "local-fallback"
    checkpoint_path = Path(args.checkpoint)
    saved_predictions: Dict[str, Dict[str, object]] = {}
    if effective_mode == "gemini-live" and checkpoint_path.exists():
        saved_predictions = json.loads(checkpoint_path.read_text(encoding="utf-8"))

    print(f"=== Evaluación IA SkillFISI ({len(cases)} proyectos | modo={effective_mode}) ===")

    rows: List[Dict[str, object]] = []
    total_tp = total_fp = total_fn = 0

    for case in cases:
        pid = case["project_id"]
        if effective_mode == "gemini-live":
            safe_text = case["evidence_text"][: service.max_chars]
            text_hash = service._compute_hash(safe_text)
            service._cache_stats["total_requests"] += 1
            if pid in saved_predictions:
                service._cache_stats["misses"] += 1
                dumped = saved_predictions[pid]
                service._cache[text_hash] = dumped
                predicted = dumped["stack_tecnologico"]
            elif text_hash in service._cache:
                service._cache_stats["hits"] += 1
                predicted = service._cache[text_hash]["stack_tecnologico"]
            else:
                service._cache_stats["misses"] += 1
                schema = call_gemini_with_backoff(service, safe_text, pid)
                dumped = schema.model_dump()
                service._cache[text_hash] = dumped
                saved_predictions[pid] = dumped
                checkpoint_path.write_text(json.dumps(saved_predictions, indent=2, ensure_ascii=False), encoding="utf-8")
                predicted = dumped["stack_tecnologico"]
                time.sleep(4.2)
        else:
            extraction = service.extract_skills_and_summary(case["evidence_text"])
            predicted = extraction["data"]["stack_tecnologico"]

        expected = case["expected_tech_stack"]
        tp, fp, fn, prec, rec, f1 = evaluate_case(predicted, expected)
        total_tp += tp
        total_fp += fp
        total_fn += fn

        rows.append(
            {
                "project_id": pid,
                "title": case["title"],
                "course_name": case["course_name"],
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "precision": prec,
                "recall": rec,
                "f1": f1,
            }
        )
        print(
            f"[{pid}] TP={tp} FP={fp} FN={fn} | "
            f"Prec={prec * 100:5.1f}% Rec={rec * 100:5.1f}% F1={f1 * 100:5.1f}%"
        )

    if cases:
        second_call = service.extract_skills_and_summary(cases[0]["evidence_text"])
        assert second_call["cached"] is True

    global_precision = calculate_precision(total_tp, total_fp) if (total_tp + total_fp) > 0 else 0.0
    global_recall = calculate_recall(total_tp, total_fn) if (total_tp + total_fn) > 0 else 0.0
    global_f1 = compute_f1(global_precision, global_recall)
    cache_metrics = service.get_cache_metrics()

    print("\n--- RESUMEN GLOBAL ---")
    print(f"TP={total_tp} | FP={total_fp} | FN={total_fn}")
    print(f"Precisión Global : {global_precision * 100:.2f}% (meta >= {MINIMUM_PRECISION * 100:.1f}%)")
    print(f"Recall Global    : {global_recall * 100:.2f}% (meta >= {MINIMUM_RECALL * 100:.1f}%)")
    print(f"F1-Score Global  : {global_f1 * 100:.2f}%")
    print(f"Caché SHA-256    : {cache_metrics}")

    if args.limit == 40:
        report_content = render_markdown_report(
            rows=rows,
            mode_used=effective_mode,
            model_name="gemini-3.5-flash-lite" if effective_mode == "gemini-live" else "heuristica-local",
            total_tp=total_tp,
            total_fp=total_fp,
            total_fn=total_fn,
            global_precision=global_precision,
            global_recall=global_recall,
            global_f1=global_f1,
            cache_metrics=cache_metrics,
        )
        report_path = Path(args.report)
        report_path.write_text(report_content, encoding="utf-8")
        print(f"Reporte generado en: {report_path}")

    meets_targets = global_precision >= MINIMUM_PRECISION and global_recall >= MINIMUM_RECALL
    return 0 if meets_targets else 1


if __name__ == "__main__":
    raise SystemExit(main())
