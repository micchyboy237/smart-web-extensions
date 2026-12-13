from jet.db.qdrant.config import QDRANT_URL
from qdrant_client import QdrantClient

COLLECTION_NAME = "jav_videos"

client = QdrantClient(url=QDRANT_URL)
info = client.get_collection(COLLECTION_NAME)
cluster_info = client.collection_cluster_info(COLLECTION_NAME)

print(f"=== Collection Info: {COLLECTION_NAME} ===\n")

# 1. General Status & Stats
print("--- General Status ---")
print(f"Status: {info.status}")
print(f"Optimizer Status: {info.optimizer_status}")
print(f"Created At: {info.created_at}")
print(f"Total Points: {info.points_count}")
print(f"Indexed Vectors Count: {info.indexed_vectors_count}")
print(f"Segments Count: {info.segments_count}")
if info.warnings:
    print(f"Warnings: {info.warnings}")

# 2. Vector Configuration (Dense)
print("\n--- Dense Vector Config ---")
vectors_config = info.config.params.vectors
if vectors_config:
    if isinstance(vectors_config, dict):
        for name, params in vectors_config.items():
            print(f"  Vector '{name}':")
            print(f"    Size: {params.size}")
            print(f"    Distance: {params.distance}")
            print(f"    Datatype: {params.datatype}")
            if params.on_disk is not None:
                print(f"    On Disk: {params.on_disk}")
    else:
        # Single unnamed vector
        print(f"  Default Vector:")
        print(f"    Size: {vectors_config.size}")
        print(f"    Distance: {vectors_config.distance}")
        print(f"    Datatype: {vectors_config.datatype}")
else:
    print("  No dense vectors configured.")

# 3. Sparse Vector Configuration
print("\n--- Sparse Vector Config ---")
sparse_config = info.config.params.sparse_vectors
if sparse_config:
    for name, params in sparse_config.items():
        print(f"  Sparse Vector '{name}':")
        if params.index:
            print(
                f"    Index Type: {params.index.index_type if hasattr(params.index, 'index_type') else 'Default'}"
            )
            print(f"    Full Scan Threshold: {params.index.full_scan_threshold}")

        # Check for Modifier (IDF)
        if params.modifier:
            # Assuming 'idf' is the string representation of the IDF modifier enum value
            if str(params.modifier).lower() == "idf":
                print(f"    Uses IDF: Yes")
            else:
                print(f"    Uses IDF: No")
        else:
            print(f"    Uses IDF: No")
else:
    print("  No sparse vectors configured.")

# 4. Payload Indices Schema
print("\n--- Payload Indices ---")
if info.payload_schema:
    for field_name, index_info in info.payload_schema.items():
        print(f"  Field: '{field_name}'")
        print(f"    Data Type: {index_info.data_type}")
        print(f"    Indexed Points: {index_info.points}")
        if index_info.params:
            # Convert params to dict for cleaner printing if it's a Pydantic model
            params_dict = (
                index_info.params.model_dump()
                if hasattr(index_info.params, "model_dump")
                else index_info.params
            )
            print(f"    Params: {params_dict}")
else:
    print("  No payload indices found.")

# 5. HNSW Index Configuration
print("\n--- HNSW Index Config ---")
hnsw = info.config.hnsw_config
print(f"  M (Edges per node): {hnsw.m}")
print(f"  Ef Construct: {hnsw.ef_construct}")
print(f"  Full Scan Threshold: {hnsw.full_scan_threshold}")
print(f"  Max Indexing Threads: {hnsw.max_indexing_threads}")
print(f"  On Disk: {hnsw.on_disk}")
print(f"  Payload M: {hnsw.payload_m}")

# 6. Optimizer Configuration
print("\n--- Optimizer Config ---")
opt = info.config.optimizer_config
print(f"  Deleted Threshold: {opt.deleted_threshold}")
print(f"  Vacuum Min Vector Number: {opt.vacuum_min_vector_number}")
print(f"  Default Segment Number: {opt.default_segment_number}")
print(f"  Indexing Threshold: {opt.indexing_threshold}")
print(f"  Flush Interval Sec: {opt.flush_interval_sec}")
print(f"  Max Optimization Threads: {opt.max_optimization_threads}")

# 7. Quantization Configuration
print("\n--- Quantization Config ---")
quant = info.config.quantization_config
if quant:
    # Quantization can be Scalar, Product, Binary, or Turbo
    if hasattr(quant, "scalar"):
        print(f"  Type: Scalar ({quant.scalar.type})")
        print(f"  Always RAM: {quant.scalar.always_ram}")
    elif hasattr(quant, "product"):
        print(f"  Type: Product ({quant.product.compression})")
    elif hasattr(quant, "binary"):
        print(f"  Type: Binary")
    elif hasattr(quant, "turbo"):
        print(f"  Type: TurboQuant")
else:
    print("  Disabled")

# 8. Storage & WAL Config
print("\n--- Storage & WAL Config ---")
print(f"  On Disk Payload: {info.config.params.on_disk_payload}")
wal = info.config.wal_config
if wal:
    print(f"  WAL Capacity MB: {wal.wal_capacity_mb}")
    print(f"  WAL Segments Ahead: {wal.wal_segments_ahead}")

# 9. Cluster & Shard Distribution
print("\n--- Cluster & Shard Info ---")
print(f"Peer ID: {cluster_info.peer_id}")
print(f"Total Shards: {cluster_info.shard_count}")

print("\n  Local Shards:")
for shard in cluster_info.local_shards:
    print(f"    Shard ID: {shard.shard_id}")
    print(f"      Key: {shard.shard_key}")
    print(f"      Points: {shard.points_count}")
    print(f"      State: {shard.state}")

print("\n  Remote Shards:")
for shard in cluster_info.remote_shards:
    print(f"    Shard ID: {shard.shard_id}")
    print(f"      Peer ID: {shard.peer_id}")
    print(f"      State: {shard.state}")

if cluster_info.shard_transfers:
    print("\n  Active Shard Transfers:")
    for transfer in cluster_info.shard_transfers:
        print(
            f"    Shard {transfer.shard_id}: {transfer.from_} -> {transfer.to} ({'Sync' if transfer.sync else 'Move'})"
        )
