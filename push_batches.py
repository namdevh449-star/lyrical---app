import subprocess
import sys

BATCH_SIZE = 2
MAX_RETRIES = 3


def run(cmd):
    print(f"\n>>> {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    print(result.stdout)
    if result.returncode != 0:
        print(result.stderr)
    return result.returncode == 0


def get_untracked_media_files():
    result = subprocess.run(
        ["git", "status", "--porcelain"],
        capture_output=True, text=True
    )
    files = []
    for line in result.stdout.splitlines():
        status = line[:2]
        path = line[3:].strip()
        if path.startswith("media/") and ("??" in status or "A" in status or "M" in status):
            files.append(path)
    return files


def batch(iterable, size):
    for i in range(0, len(iterable), size):
        yield iterable[i:i + size]


def main():
    files = get_untracked_media_files()
    if not files:
        print("No pending media files found. Everything is already tracked/committed.")
        return

    print(f"Found {len(files)} pending media file(s). Pushing in batches of {BATCH_SIZE}...\n")

    batch_num = 1
    for group in batch(files, BATCH_SIZE):
        print(f"\n===== Batch {batch_num} ({len(group)} files) =====")
        for f in group:
            print("  -", f)

        success = False
        for attempt in range(1, MAX_RETRIES + 1):
            run(["git", "add"] + group)
            run(["git", "commit", "-m", f"auto batch {batch_num}"])
            if run(["git", "push"]):
                success = True
                break
            else:
                print(f"Push failed (attempt {attempt}/{MAX_RETRIES}). Retrying...")

        if not success:
            print(f"\nBatch {batch_num} failed after {MAX_RETRIES} attempts.")
            print("Stopping here so you don't lose progress. Re-run this script to continue")
            print("once your internet connection is more stable.")
            sys.exit(1)

        batch_num += 1

    print("\nAll pending media files pushed successfully!")


if __name__ == "__main__":
    main()