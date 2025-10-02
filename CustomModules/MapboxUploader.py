import json
from io import BytesIO
from mapbox import Uploader


class MapBoxUploader:
    def __init__(self, mapbox_config_path):
        self.mapbox_config = self.read_in_json(config_file=mapbox_config_path)
        self.map_box_token = self.mapbox_config['Map_Box']['Token']
        self.username = self.mapbox_config['Map_Box']['Username']

    def upload_to_mapbox(self, gdf, tileset_name):
        """
        Uploads a GeoDataFrame to Mapbox as a vector tileset.

        This method:
        - Converts the GeoDataFrame to a GeoJSON in memory
        - Assigns a name attribute to the BytesIO object (required by Mapbox SDK)
        - Uploads to Mapbox using the user's access token and tileset ID

        Args:
            gdf (gpd.GeoDataFrame): GeoDataFrame to convert and upload.
            tileset_name (str): Unique identifier (without username) for the target Mapbox tileset.

        Example:
            tileset_name = "tornado_paths_2023" will become "your_username.tornado_paths_2023"

        Raises:
            Exception: If the upload fails, error details will be printed.
        """
        # tileset_name = self.mapbox_config['Map_Box']['TilesetNames'][f'{tileset_name}']
        try:
            # Convert GeoDataFrame to in-memory GeoJSON
            geojson_bytes = BytesIO()
            gdf.to_file(geojson_bytes, driver='GeoJSON')
            geojson_bytes.seek(0)
            geojson_bytes.name = "temp.geojson"

            # Format tileset name
            tileset_id = f"{self.username}.{tileset_name}".lower().replace(" ", "_")
            print(f"Uploading to Mapbox: {tileset_id}")

            # Upload to Mapbox
            uploader = Uploader(access_token=self.map_box_token)
            response = uploader.upload(geojson_bytes, tileset_id)

            # Check response
            if response.status_code == 201:
                print(f"{tileset_name}: Upload successful!")
            else:
                print(f"{tileset_name}: Upload failed!")
                print(response.text)

        except Exception as e:
            print(f"[ERROR] Failed to upload to Mapbox: {e}")

    def colour_shapefile_layers(self, gdf, colours_json_name, columns_map):
        colour_map = self.mapbox_config['Map_Box'][f'{colours_json_name}']
        gdf['FillColour'] = gdf[f'{columns_map}'].map(colour_map)
        return gdf
    
    def read_in_json(self, config_file) -> dict:
        """
        Reads a local JSON configuration file and returns its content as a
        dictionary.

        Returns:
            dict: The parsed JSON data as a dictionary.
        """
        with open(config_file, 'r') as file:
            return json.load(file)


if __name__ == '__main__':
    MapBoxUploader()