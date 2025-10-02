import json
import os
import zipfile
import io
import boto3
from botocore.config import Config
import pandas as pd
import requests
from pathlib import Path, PurePosixPath
import tempfile
import geopandas as gpd
from botocore.exceptions import ClientError


class S3Uploader:
    """
    A class to interact with AWS S3 object storage, supporting file uploads, downloads,
    bucket creation, and file existence checks.
    """

    def __init__(self, s3_config):
        if isinstance(s3_config, str):
            config = self.read_in_json(s3_config)
        elif isinstance(s3_config, dict):
            config = s3_config
        else:
            raise ValueError("Provide a file path or dictionary as config.")

        aws_config = config['s3_connection']
        self.aws_access_key = aws_config['aws_access_key_id']
        self.aws_secret_access_key = aws_config['aws_secret_access_key']
        self.region = aws_config['region_name']
        self.session_token = aws_config.get('aws_session_token')

        self.buckets = config.get('bucket_names', {})
        self.file_names = config.get('file_names', {})
        self.s3_client = self.create_s3_client()

    def read_in_json(self, config_file):
        with open(config_file, 'r') as file:
            return json.load(file)

    def create_s3_client(self):
        return boto3.client(
            's3',
            aws_access_key_id=self.aws_access_key,
            aws_secret_access_key=self.aws_secret_access_key,
            aws_session_token=self.session_token,
            region_name=self.region,
            config=Config()
        )

    def list_all_buckets(self):
        try:
            response = self.s3_client.list_buckets()
            return [bucket['Name'] for bucket in response['Buckets']]
        except Exception as e:
            print(f"[ERROR] Listing buckets: {e}")
            return []

    def list_all_files_in_bucket(self, bucket_name, prefix=None):
        bucket_files = []
        continuation_token = None
        try:
            while True:
                list_kwargs = {
                    'Bucket': bucket_name,
                    'Prefix': prefix or "",
                    'MaxKeys': 1000
                }
                if continuation_token:
                    list_kwargs['ContinuationToken'] = continuation_token
                response = self.s3_client.list_objects_v2(**list_kwargs)
                bucket_files.extend([obj['Key'] for obj in response.get('Contents', [])])
                if not response.get('IsTruncated'):
                    break
                continuation_token = response.get('NextContinuationToken')
            return bucket_files
        except Exception as e:
            print(f"[ERROR] Could not list files in bucket '{bucket_name}': {e}")
            return []

    def list_files_in_folder(self, bucket_name, folder, recursive=True):
        """
        List all files inside a specific folder in an S3 bucket.

        Args:
            bucket_name (str): Name of the bucket.
            folder (str): Folder/prefix to list files.
            recursive (bool): If False, returns only files directly under `folder` (no subfolders).

        Returns:
            list: List of file keys in the specified folder.
        """
        bucket_files = []
        continuation_token = None

        # Ensure prefix ends with /
        prefix = folder.strip("/")
        if prefix:
            prefix = prefix + "/"

        try:
            while True:
                list_kwargs = {
                    'Bucket': bucket_name,
                    'Prefix': prefix,
                    'MaxKeys': 1000
                }

                if not recursive:
                    list_kwargs['Delimiter'] = '/'

                if continuation_token:
                    list_kwargs['ContinuationToken'] = continuation_token

                response = self.s3_client.list_objects_v2(**list_kwargs)

                # Append only real files (skip "folder" placeholders)
                bucket_files.extend(
                    [obj['Key'] for obj in response.get('Contents', []) if
                     not obj['Key'].endswith('/')]
                )

                if not response.get('IsTruncated'):
                    break

                continuation_token = response.get('NextContinuationToken')

            return bucket_files

        except Exception as e:
            print(
                f"[ERROR] Could not list files in folder '{folder}' in bucket '{bucket_name}': {e}")
            return []

    def create_bucket(self, bucket_name):
        try:
            existing_buckets = self.list_all_buckets()
            if bucket_name not in existing_buckets:
                self.s3_client.create_bucket(Bucket=bucket_name)
                print(f'{bucket_name} created successfully.')
        except ClientError as e:
            print(f'Error creating bucket: {e}')

    def check_file(self, bucket_name, file_name):
        try:
            self.s3_client.head_object(Bucket=bucket_name, Key=file_name)
            return True
        except ClientError as e:
            if e.response['Error']['Code'] == '404':
                return False
            print(f"Error occurred: {e}")
            return False

    def upload_parquet(self, bucket_name, dataset, file_name):
        try:
            self.create_bucket(bucket_name)
            file_obj = io.BytesIO()
            dataset.to_parquet(file_obj, engine='pyarrow', index=False)
            file_obj.seek(0)
            self.s3_client.upload_fileobj(file_obj, bucket_name, file_name)
            print(f'File "{str(os.path.splitext(os.path.basename(file_name))[0])}" uploaded to S3 bucket "{bucket_name}" successfully.')
        except Exception as e:
            print(f"Error uploading Parquet file: {e}")

    def append_parquet(self, bucket_name, new_data, file_name):
        try:
            self.create_bucket(bucket_name)
            existing_files = self.list_all_files_in_bucket(bucket_name)
            if file_name in existing_files:
                existing_data = self.load_parquet(bucket_name, file_name)
                combined_data = pd.concat([existing_data, new_data], ignore_index=True).drop_duplicates()
            else:
                combined_data = new_data
            file_obj = io.BytesIO()
            combined_data.to_parquet(file_obj, engine='pyarrow', index=False)
            file_obj.seek(0)
            self.s3_client.upload_fileobj(file_obj, bucket_name, file_name)
            print(f'File "{str(os.path.splitext(os.path.basename(file_name))[0])}" written to S3 bucket "{bucket_name}".')
        except Exception as e:
            print(f"[ERROR] append_parquet: {e}")

    def upload_file(self, bucket_name, file_obj, file_name):
        try:
            self.create_bucket(bucket_name)
            file_obj.seek(0)
            if not self.check_file(bucket_name, file_name):
                self.s3_client.upload_fileobj(file_obj, bucket_name, file_name)
                print(f'File "{file_name}" uploaded to S3 bucket "{bucket_name}" successfully.')
        except Exception as e:
            print(f"Error uploading file: {e}")

    def upload_txt(self, bucket_name, text_data, file_name):
        try:
            file_obj = io.BytesIO(text_data.encode('utf-8'))
            self.upload_file(bucket_name, file_obj, file_name)
        except Exception as e:
            print(f"Error uploading text file: {e}")

    def upload_geodf(self, bucket_name, gdf, file_name):
        try:
            for col in gdf.select_dtypes(include=['datetime64[ns]', 'datetime64[ns, UTC]']):
                gdf[col] = gdf[col].astype(str)
            geojson_str = gdf.to_json()
            geojson_bytes = io.BytesIO(geojson_str.encode('utf-8'))
            self.upload_file(bucket_name, geojson_bytes, file_name)
        except Exception as e:
            print(f"Failed to upload GeoDataFrame: {e}")

    def load_parquet(self, bucket_name, file_name):
        try:
            file_obj = io.BytesIO()
            self.s3_client.download_fileobj(bucket_name, file_name, file_obj)
            file_obj.seek(0)
            return pd.read_parquet(file_obj, engine='pyarrow')
        except Exception as e:
            print(f"Failed to load Parquet file: {e}")
            return pd.DataFrame()

    def load_geojson(self, bucket_name, file_name):
        try:
            file_obj = io.BytesIO()
            self.s3_client.download_fileobj(bucket_name, file_name, file_obj)
            file_obj.seek(0)
            return gpd.read_file(file_obj)
        except Exception as e:
            print(f"Failed to load GeoJSON file: {e}")
            return gpd.GeoDataFrame()

    def upload_shapefile(self, bucket_name, geo_df, file_name):
        """
        Upload a shapefile set (.shp/.shx/.dbf/.prj/.cpg if present) to S3.
        `file_name` should be the full POSIX key including the .shp, e.g.:
          'da-noaa-data-extraction/2024/processed-files/master_test_cone_shapefile.shp'
        """
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                # Use only a local basename for temp files
                posix_key = PurePosixPath(file_name)  # keep POSIX separators for S3 keys
                local_base = Path(tmpdir) / posix_key.stem  # local file base (no ext)

                # Write shapefile locally (will create .shp/.shx/.dbf and .prj if CRS set)
                geo_df.to_file(local_base.with_suffix(".shp"), driver="ESRI Shapefile")

                # Include optional .cpg if Fiona/GDAL created it, ignore if missing
                exts = [".shp", ".shx", ".dbf", ".prj", ".cpg"]
                for ext in exts:
                    part_path = local_base.with_suffix(ext)
                    if part_path.exists():
                        s3_key = str(posix_key.with_suffix(ext))  # POSIX S3 key
                        self.s3_client.upload_file(str(part_path), bucket_name, s3_key)

        except Exception as e:
            print(f"[ERROR] Failed to upload shapefile to '{bucket_name}/{file_name}': {e}")


    def load_shapefile(self, bucket_name: str, file_name: str):
        """
        Download a shapefile set (.shp, .shx, .dbf; .prj optional) from S3 and load it.
        `file_name` must be the S3 key (POSIX path), e.g.:
          'da-noaa-data-extraction/2024/cone/2024-cone-shapefiles/al012024-001A_5day_pgn.shp'
        """
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                local_dir = Path(tmpdir)

                # Build POSIX key prefix (no extension)
                posix_key = PurePosixPath(file_name)
                base_prefix = str(posix_key.with_suffix(""))  # e.g. .../al012024-001A_5day_pgn

                required_exts = [".shp", ".shx", ".dbf"]
                optional_exts = [".prj", ".cpg"]  # add .cpg if present

                # Download required parts; fail early if any missing
                missing = []
                for ext in required_exts + optional_exts:
                    key = f"{base_prefix}{ext}"  # POSIX key for S3
                    local_file = local_dir / PurePosixPath(key).name  # local filename only
                    try:
                        self.s3_client.download_file(bucket_name, key, str(local_file))
                    except ClientError as e:
                        if ext in required_exts:
                            missing.append(ext)
                    except Exception:
                        if ext in required_exts:
                            missing.append(ext)

                if missing:
                    print(f"[ERROR] Missing required shapefile component(s): {', '.join(missing)}")
                    print(f"       Checked prefix: {base_prefix}")
                    return gpd.GeoDataFrame()

                # Open the exact .shp we just downloaded
                shp_local = local_dir / PurePosixPath(f"{base_prefix}.shp").name
                return gpd.read_file(shp_local)

        except Exception as e:
            print(
                f"[ERROR] Error loading shapefile '{file_name}' from bucket '{bucket_name}': {e}")
            return gpd.GeoDataFrame()

    def download_extract_zips(self, link, zip_bucket_name, zip_filename, extract_bucket_name, extract_file_name):
        if self.check_file(zip_bucket_name, zip_filename):
            print(f"ZIP already exists in S3: {zip_filename}")
            return

        print(f"Streaming ZIP from: {link}")
        response = requests.get(link)
        if response.status_code != 200:
            print(f"Failed to fetch ZIP. Status: {response.status_code}")
            return

        zip_content = response.content
        try:
            self.upload_file(
                bucket_name=zip_bucket_name,
                file_obj=io.BytesIO(zip_content),
                file_name=zip_filename
            )
        except Exception as e:
            print(f"[ERROR] Failed to upload ZIP to S3: {e}")
            return

        try:
            with zipfile.ZipFile(io.BytesIO(zip_content)) as zip_ref:
                for member in zip_ref.infolist():
                    if member.is_dir():
                        continue
                    extracted_file = zip_ref.read(member)
                    self.upload_file(
                        bucket_name=extract_bucket_name,
                        file_obj=io.BytesIO(extracted_file),
                        file_name=f'{extract_file_name}{member.filename}'
                    )
                    print(f'Zips extracted and saved to {extract_bucket_name}, as {member.filename}')
        except zipfile.BadZipFile:
            print(f"[ERROR] Invalid ZIP file: {zip_filename}")

    def get_object(self, bucket_name, file_name):
        try:
            response = self.s3_client.get_object(Bucket=bucket_name, Key=file_name)
            return io.BytesIO(response['Body'].read())
        except Exception as e:
            print(f"[ERROR] Failed to get object: {e}")
            return None
