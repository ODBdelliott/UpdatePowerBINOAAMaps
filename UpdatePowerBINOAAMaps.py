import pandas as pd
from CustomModules.S3_Uploader import S3Uploader
from CustomModules.MapboxUploader import MapBoxUploader

class UpdatePowerBINOAAMaps:
    def __init__(self):
        #Initialise S3
        self.s3 = S3Uploader(s3_config='CustomModules/ConfigFiles/s3_config.json')
        self.bucket = 'graham-test-cone-data-s3'
        #Load Master WSP Shapefile
        self.master_wsp_shapefile = self.s3.load_shapefile(
            bucket_name=self.bucket, 
            file_name='da-noaa-data-extraction/2025/processed-files/master-wsp-shapefiles/master_wsp_shapefile.shp'
            )

        #Initialise Mapbox
        self.mapbox = MapBoxUploader(mapbox_config_path='CustomModules/ConfigFiles/mapbox_config.json')

        self.wsp_adv = input('Please Enter the Advisory you wish to process: ')
        self.wsp_prefix = (self.wsp_adv.split('wsp', 1)[0] + 'wsp') if 'wsp' in self.wsp_adv else (self.wsp_adv.rstrip('_') + '_wsp')
        mask = self.master_wsp_shapefile["File"].str.startswith(self.wsp_prefix, na=False)
        self.master_wsp_shapefile_filtered = self.master_wsp_shapefile.loc[mask].copy()

        self.upload_coloured_wsp_shapefiles(gdf=self.master_wsp_shapefile_filtered)
        

    def upload_coloured_wsp_shapefiles(self, gdf):
        coloured_gdf = self.mapbox.colour_shapefile_layers(gdf=gdf, colours_json_name='WSPColours', columns_map='Percentage')

        wind_speeds = coloured_gdf['WSpeed_KNT'].unique()

        for wind_speed in wind_speeds:
            tileset_name = f'{self.wsp_prefix}_{wind_speed}knts'
            print(f'Processing - {tileset_name}')
            
            # Filtering geo_df by unique WSpeed
            filtered_sf = coloured_gdf.loc[coloured_gdf['WSpeed_KNT'].eq(wind_speed)].copy()
            print(f'Filtered to {tileset_name}, found {len(filtered_sf)} records')

            # Uploading Filtered Geo_DF to S3
            self.s3.upload_shapefile(bucket_name=self.bucket, geo_df=filtered_sf, file_name=f'da-noaa-data-extraction/2025/processed-files/mapbox/{wind_speed}-knts/wsp-{wind_speed}')
            new_sf = self.s3.load_shapefile(bucket_name=self.bucket, file_name=f'da-noaa-data-extraction/2025/processed-files/mapbox/{wind_speed}-knts/wsp-{wind_speed}')
            self.mapbox.upload_to_mapbox(gdf=new_sf, tileset_name=tileset_name)
if __name__ == "__main__":
    UpdatePowerBINOAAMaps()
