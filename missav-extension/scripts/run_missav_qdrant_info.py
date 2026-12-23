import shutil
from pathlib import Path

from jet.db.qdrant.config import QDRANT_URL
from qdrant_client import QdrantClient

COLLECTION_NAME = "jav_videos_v2"

# Setup Output Directory
OUTPUT_DIR = Path(__file__).parent / "generated" / Path(__file__).stem
shutil.rmtree(OUTPUT_DIR, ignore_errors=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

client = QdrantClient(url=QDRANT_URL)
info = client.get_collection(COLLECTION_NAME)
cluster_info = client.collection_cluster_info(COLLECTION_NAME)

# Initialize markdown content
md_content = f"# Collection Info: {COLLECTION_NAME}\n\n"

print(f"=== Collection Info: {COLLECTION_NAME} ===\n")

# 1. General Status & Stats
print("--- General Status ---")
md_content += "## General Status\n\n"
stats = [
    ("Status", info.status),
    ("Optimizer Status", info.optimizer_status),
    ("Created At", info.created_at),
    ("Total Points", info.points_count),
    ("Indexed Vectors Count", info.indexed_vectors_count),
    ("Segments Count", info.segments_count),
]
for label, value in stats:
    line = f"{label}: {value}"
    print(line)
    md_content += f"- **{label}**: `{value}`\n"

if info.warnings:
    warn_line = f"Warnings: {info.warnings}"
    print(warn_line)
    md_content += f"\n> **Warnings**: {info.warnings}\n"

# 2. Vector Configuration (Dense)
print("\n--- Dense Vector Config ---")
md_content += "\n## Dense Vector Config\n\n"
vectors_config = info.config.params.vectors
if vectors_config:
    if isinstance(vectors_config, dict):
        for name, params in vectors_config.items():
            header = f"Vector '{name}'"
            print(f"  {header}:")
            md_content += f"### {header}\n\n"

            dense_stats = [
                ("Size", params.size),
                ("Distance", params.distance),
                ("Datatype", params.datatype),
            ]
            if params.on_disk is not None:
                dense_stats.append(("On Disk", params.on_disk))

            for label, value in dense_stats:
                line = f"    {label}: {value}"
                print(line)
                md_content += f"- **{label}**: `{value}`\n"
    else:
        # Single unnamed vector
        header = "Default Vector"
        print(f"  {header}:")
        md_content += f"### {header}\n\n"

        dense_stats = [
            ("Size", vectors_config.size),
            ("Distance", vectors_config.distance),
            ("Datatype", vectors_config.datatype),
        ]
        for label, value in dense_stats:
            line = f"    {label}: {value}"
            print(line)
            md_content += f"- **{label}**: `{value}`\n"
else:
    msg = "No dense vectors configured."
    print(msg)
    md_content += f"*{msg}*\n"

# 3. Sparse Vector Configuration
print("\n--- Sparse Vector Config ---")
md_content += "\n## Sparse Vector Config\n\n"
sparse_config = info.config.params.sparse_vectors
if sparse_config:
    for name, params in sparse_config.items():
        header = f"Sparse Vector '{name}'"
        print(f"  {header}:")
        md_content += f"### {header}\n\n"

        if params.index:
            index_type = (
                params.index.index_type
                if hasattr(params.index, "index_type")
                else "Default"
            )
            line1 = f"    Index Type: {index_type}"
            line2 = f"    Full Scan Threshold: {params.index.full_scan_threshold}"
            print(line1)
            print(line2)
            md_content += f"- **Index Type**: `{index_type}`\n"
            md_content += (
                f"- **Full Scan Threshold**: `{params.index.full_scan_threshold}`\n"
            )

        # Check for Modifier (IDF)
        if params.modifier:
            if str(params.modifier).lower() == "idf":
                idf_status = "Yes"
            else:
                idf_status = "No"
        else:
            idf_status = "No"

        idf_line = f"    Uses IDF: {idf_status}"
        print(idf_line)
        md_content += f"- **Uses IDF**: `{idf_status}`\n"
else:
    msg = "No sparse vectors configured."
    print(msg)
    md_content += f"*{msg}*\n"

# 4. Payload Indices Schema
print("\n--- Payload Indices ---")
md_content += "\n## Payload Indices\n\n"
if info.payload_schema:
    for field_name, index_info in info.payload_schema.items():
        header = f"Field: '{field_name}'"
        print(f"  {header}")
        md_content += f"### {header}\n\n"

        payload_stats = [
            ("Data Type", index_info.data_type),
            ("Indexed Points", index_info.points),
        ]

        for label, value in payload_stats:
            line = f"    {label}: {value}"
            print(line)
            md_content += f"- **{label}**: `{value}`\n"

        if index_info.params:
            params_dict = (
                index_info.params.model_dump()
                if hasattr(index_info.params, "model_dump")
                else index_info.params
            )
            params_line = f"    Params: {params_dict}"
            print(params_line)
            md_content += f"- **Params**:\n  ```json\n  {params_dict}\n  ```\n"
else:
    msg = "No payload indices found."
    print(msg)
    md_content += f"*{msg}*\n"

# 5. HNSW Index Configuration
print("\n--- HNSW Index Config ---")
md_content += "\n## HNSW Index Config\n\n"
hnsw = info.config.hnsw_config
hnsw_stats = [
    ("M (Edges per node)", hnsw.m),
    ("Ef Construct", hnsw.ef_construct),
    ("Full Scan Threshold", hnsw.full_scan_threshold),
    ("Max Indexing Threads", hnsw.max_indexing_threads),
    ("On Disk", hnsw.on_disk),
    ("Payload M", hnsw.payload_m),
]
for label, value in hnsw_stats:
    line = f"  {label}: {value}"
    print(line)
    md_content += f"- **{label}**: `{value}`\n"

# 6. Optimizer Configuration
print("\n--- Optimizer Config ---")
md_content += "\n## Optimizer Config\n\n"
opt = info.config.optimizer_config
opt_stats = [
    ("Deleted Threshold", opt.deleted_threshold),
    ("Vacuum Min Vector Number", opt.vacuum_min_vector_number),
    ("Default Segment Number", opt.default_segment_number),
    ("Indexing Threshold", opt.indexing_threshold),
    ("Flush Interval Sec", opt.flush_interval_sec),
    ("Max Optimization Threads", opt.max_optimization_threads),
]
for label, value in opt_stats:
    line = f"  {label}: {value}"
    print(line)
    md_content += f"- **{label}**: `{value}`\n"

# 7. Quantization Configuration
print("\n--- Quantization Config ---")
md_content += "\n## Quantization Config\n\n"
quant = info.config.quantization_config
if quant:
    if hasattr(quant, "scalar"):
        q_type = f"Scalar ({quant.scalar.type})"
        q_ram = quant.scalar.always_ram
    elif hasattr(quant, "product"):
        q_type = f"Product ({quant.product.compression})"
        q_ram = None
    elif hasattr(quant, "binary"):
        q_type = "Binary"
        q_ram = None
    elif hasattr(quant, "turbo"):
        q_type = "TurboQuant"
        q_ram = None
    else:
        q_type = "Unknown"
        q_ram = None

    print(f"  Type: {q_type}")
    md_content += f"- **Type**: `{q_type}`\n"

    if q_ram is not None:
        print(f"  Always RAM: {q_ram}")
        md_content += f"- **Always RAM**: `{q_ram}`\n"
else:
    msg = "Disabled"
    print(msg)
    md_content += f"*{msg}*\n"

# 8. Storage & WAL Config
print("\n--- Storage & WAL Config ---")
md_content += "\n## Storage & WAL Config\n\n"
storage_line = f"  On Disk Payload: {info.config.params.on_disk_payload}"
print(storage_line)
md_content += f"- **On Disk Payload**: `{info.config.params.on_disk_payload}`\n"

wal = info.config.wal_config
if wal:
    wal_stats = [
        ("WAL Capacity MB", wal.wal_capacity_mb),
        ("WAL Segments Ahead", wal.wal_segments_ahead),
    ]
    for label, value in wal_stats:
        line = f"  {label}: {value}"
        print(line)
        md_content += f"- **{label}**: `{value}`\n"

# 9. Cluster & Shard Distribution
print("\n--- Cluster & Shard Info ---")
md_content += "\n## Cluster & Shard Info\n\n"
cluster_stats = [
    ("Peer ID", cluster_info.peer_id),
    ("Total Shards", cluster_info.shard_count),
]
for label, value in cluster_stats:
    line = f"{label}: {value}"
    print(line)
    md_content += f"- **{label}**: `{value}`\n"

print("\nLocal Shards:")
md_content += "\n### Local Shards\n\n"
for shard in cluster_info.local_shards:
    shard_info = [
        ("Shard ID", shard.shard_id),
        ("Key", shard.shard_key),
        ("Points", shard.points_count),
        ("State", shard.state),
    ]
    for label, value in shard_info:
        line = f"    {label}: {value}"
        print(line)
        md_content += f"- **{label}**: `{value}`\n"
    md_content += "\n"

print("\nRemote Shards:")
md_content += "### Remote Shards\n\n"
for shard in cluster_info.remote_shards:
    shard_info = [
        ("Shard ID", shard.shard_id),
        ("Peer ID", shard.peer_id),
        ("State", shard.state),
    ]
    for label, value in shard_info:
        line = f"    {label}: {value}"
        print(line)
        md_content += f"- **{label}**: `{value}`\n"
    md_content += "\n"

if cluster_info.shard_transfers:
    print("\nActive Shard Transfers:")
    md_content += "### Active Shard Transfers\n\n"
    for transfer in cluster_info.shard_transfers:
        transfer_type = "Sync" if transfer.sync else "Move"
        line = f"    Shard {transfer.shard_id}: {transfer.from_} -> {transfer.to} ({transfer_type})"
        print(line)
        md_content += f"- **Shard {transfer.shard_id}**: `{transfer.from_}` -> `{transfer.to}` ({transfer_type})\n"

# Save Markdown File
output_file = OUTPUT_DIR / "collection_info.md"
with open(output_file, "w", encoding="utf-8") as f:
    f.write(md_content)

print(f"\n✅ Markdown report saved to: {output_file}")
