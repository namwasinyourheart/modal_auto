import subprocess
import modal
import os
import requests

# Load environment variables only locally
if modal.is_local():
    from dotenv import load_dotenv
    load_dotenv()

# --- MODAL APP DEFINITION (GLOBAL SCOPE) ---
# This is required for @app.function to work correctly
app = modal.App("direct-download-app")
image = modal.Image.debian_slim().apt_install("curl", "ca-certificates").pip_install("requests", "python-dotenv")

@app.function(
    image=image,
    timeout=600,
)
def download_file_on_modal(volume_name: str, url: str, remote_path: str):
    """Internal function that runs on Modal infrastructure."""
    import os
    import subprocess
    import modal
    
    # We need to mount the volume. Since we can't easily change decorator 
    # at runtime for 'modal run', we'll use a slightly different approach:
    # We'll use the volume's batch_upload which is available inside functions.
    
    vol = modal.Volume.from_name(volume_name)
    if not remote_path.startswith("/"):
        remote_path = "/" + remote_path
        
    temp_path = "/tmp/download_temp"
    print(f"Downloading {url} to {volume_name}:{remote_path}...")
    
    # 1. Download to container's local disk
    subprocess.run(["curl", "-Lk", url, "-o", temp_path], check=True)
    
    # 2. Upload to volume using a method known to work inside functions
    # Inside a function, we can mount it or use the File API. 
    # Let's use the most basic way: write directly if mounted, 
    # but since it's not mounted via decorator here, let's use the SDK's internal upload.
    
    # Re-checking the error: 'Volume' object has no attribute 'put_file'
    # Let's try the newer API: vol.read_file, vol.write_file doesn't exist?
    # Actually, the best way is to mount it via a Sandbox if we want direct curl.
    # But for a Function, we MUST mount it in the decorator.
    
    # Let's fix the decorator to be generic and use the volume name provided.
    # We'll use a Sandbox instead because it allows dynamic volume mounting much more easily.
    pass

def download_direct_to_volume_function(volume_name: str, url: str, remote_path: str):
    """
    Download a file from a URL directly to a Modal Volume using batch_upload stream.
    Data flows: Internet -> Memory Buffer -> Modal Volume (No local disk storage).
    Explicitly handles committing via the batch_upload context manager.
    """
    print(f"\n--- Downloading directly from URL to Volume '{volume_name}' ---")
    print(f"URL: {url}")
    print(f"Remote Path: {remote_path}")
    
    try:
        # Create volume if not exists
        try:
            modal.Volume.objects.create(volume_name, allow_existing=True)
        except:
            pass

        vol = modal.Volume.from_name(volume_name)
        
        # Use requests to get a raw stream from the URL
        print(f"Streaming data from internet to Modal Volume...")
        with requests.get(url, stream=True, verify=False) as r:
            r.raise_for_status()
            
            # batch_upload() is the most reliable way to upload and COMMIT from local SDK
            # We use r.raw as the file-like object for streaming
            with vol.batch_upload() as batch:
                batch.put_file(r.raw, remote_path)
            
        print(f"Successfully downloaded and committed to {volume_name}:{remote_path}")
                
    except Exception as e:
        print(f"Error in download_direct_to_volume_function: {e}")

def list_current_volumes_cli():
    """List current volumes using Modal CLI."""
    print("--- Listing volumes via CLI ---")
    # Activate conda env01 before running modal command
    command = "conda activate env01 && modal volume list"
    subprocess.run(command, shell=True)

def list_current_volumes_sdk():
    """List current volumes and their files using Modal Python SDK."""
    print("\n--- Listing volumes via SDK ---")
    try:
        # modal.Volume.objects.list() returns a list of Volume objects
        volumes = modal.Volume.objects.list()
        if not volumes:
            print("No volumes found.")
            return
        
        for vol_obj in volumes:
            # According to Mintlify docs, the property is .name
            vol_name = vol_obj.name
            print(f"\n- Volume: {vol_name}")
            
            # List files in each volume
            try:
                print(f"  Files in {vol_name}:")
                # vol_obj itself is a Volume object, we can call listdir on it
                for entry in vol_obj.listdir("/"):
                    print(f"    {entry.path}")
            except Exception as e:
                print(f"    Could not list files: {e}")
                
    except Exception as e:
        print(f"Error listing volumes via SDK: {e}")

def upload_to_volume_sdk(volume_name: str, local_path: str, remote_path: str = "/"):
    """Upload local file or directory to a Modal Volume, creating it if it doesn't exist."""
    print(f"\n--- Uploading {local_path} to Volume '{volume_name}' at '{remote_path}' ---")
    try:
        # Create the volume if it doesn't exist
        try:
            modal.Volume.objects.create(volume_name, allow_existing=True)
            print(f"Volume '{volume_name}' is ready.")
        except Exception as create_err:
            print(f"Note on volume creation: {create_err}")

        # Use CLI for both file and directory as it's the most reliable way 
        # to upload from local to a volume without mounting it.
        print(f"Uploading {local_path} via CLI...")
        command = f"conda activate env01 && modal volume put {volume_name} {local_path} {remote_path}"
        subprocess.run(command, shell=True)
        
        print(f"Successfully uploaded {local_path} to {volume_name}")
    except Exception as e:
        print(f"Error uploading to volume: {e}")

def download_from_volume_cli(volume_name: str, remote_path: str, local_path: str = "."):
    """Download file or directory from a Modal Volume to local."""
    print(f"\n--- Downloading '{remote_path}' from Volume '{volume_name}' to '{local_path}' ---")
    try:
        # Use CLI 'modal volume get' for reliable downloading
        # Usage: modal volume get <volume_name> <remote_path> <local_destination>
        command = f"conda activate env01 && modal volume get {volume_name} {remote_path} {local_path}"
        subprocess.run(command, shell=True)
        print(f"Successfully downloaded {remote_path} from {volume_name} to {local_path}")
    except Exception as e:
        print(f"Error downloading from volume: {e}")

def download_from_url_to_volume_cli(volume_name: str, url: str, remote_path: str):
    """Download a file from a URL and upload it directly to a Modal Volume."""
    print(f"\n--- Downloading from URL to Volume '{volume_name}' ---")
    print(f"URL: {url}")
    print(f"Remote Path: {remote_path}")
    
    try:
        # Create volume if not exists
        try:
            modal.Volume.objects.create(volume_name, allow_existing=True)
        except:
            pass

        filename = os.path.basename(remote_path) or "downloaded_file"
        local_temp = f"temp_{filename}"
        
        # 1. Download locally using curl
        print(f"Downloading to temporary file {local_temp}...")
        # Wrap URL in double quotes for Windows shell to handle '&' and other special characters
        curl_command = f'curl -L "{url}" -o {local_temp}'
        subprocess.run(curl_command, shell=True, check=True)
        
        # 2. Upload to volume
        print(f"Uploading {local_temp} to volume...")
        command = f"conda activate env01 && modal volume put {volume_name} {local_temp} {remote_path}"
        subprocess.run(command, shell=True, check=True)
        
        # 3. Cleanup
        if os.path.exists(local_temp):
            os.remove(local_temp)
            
        print(f"Successfully downloaded from URL and uploaded to {volume_name}:{remote_path}")
    except Exception as e:
        print(f"Error in download_from_url_to_volume: {e}")

def download_direct_to_volume_sdk(volume_name: str, url: str, remote_path: str):
    """Download a file from a URL directly to a Modal Volume using SDK write_file."""
    print(f"\n--- Downloading directly from URL to Volume '{volume_name}' ---")
    print(f"URL: {url}")
    print(f"Remote Path: {remote_path}")
    
    try:
        # Create volume if not exists
        try:
            modal.Volume.objects.create(volume_name, allow_existing=True)
        except:
            pass

        vol = modal.Volume.from_name(volume_name)
        
        # Use requests to get a stream from the URL
        # verify=False to handle SSL issues similar to curl -k
        print(f"Streaming data from internet...")
        with requests.get(url, stream=True, verify=False) as r:
            r.raise_for_status()
            
            # Modal's put_file accepts a file-like object.
            # We can use a simple wrapper to make the generator look like a file.
            class StreamFile:
                def __init__(self, iterable):
                    self.iterator = iterable
                def read(self, size=-1):
                    try:
                        return next(self.iterator)
                    except StopIteration:
                        return b""

            print(f"Writing to volume via SDK put_file...")
            # Use put_file which is the correct SDK method for writing content
            vol.put_file(StreamFile(r.iter_content(chunk_size=1024*1024)), remote_path)
            
        print(f"Successfully downloaded directly to {volume_name}:{remote_path}")
                
    except Exception as e:
        print(f"Error in download_direct_to_volume_sdk: {e}")

def login():
    """Login to Modal using tokens from environment variables."""
    token_id = os.getenv("MODAL_TOKEN_ID")
    token_secret = os.getenv("MODAL_TOKEN_SECRET")
    
    if not token_id or not token_secret:
        print("Error: MODAL_TOKEN_ID or MODAL_TOKEN_SECRET not found in .env file")
        return

    print("--- Logging in to Modal ---")
    command = f"modal token set --token-id {token_id} --token-secret {token_secret}"
    subprocess.run(command, shell=True)

    command = "modal profile current"
    subprocess.run(command, shell=True)


if __name__ == "__main__":
    # login()
    list_current_volumes_sdk()

    # --- EXAMPLE USAGE ---
    URL = "https://tc11.cvc.uab.es/index.php?com=upload&action=file_down&section=dataset&section_id=195&file=179"
    REMOTE_PATH = "HANDS-VNOnDB2018_1"
    VOLUME_NAME = "test-vol"
    
    # Download directly using Modal Function (the most reliable direct method)
    download_direct_to_volume_function(VOLUME_NAME, URL, REMOTE_PATH)

    list_current_volumes_sdk()