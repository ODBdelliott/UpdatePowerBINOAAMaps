import pandas as pd
from CustomModules.S3_Uploader import S3Uploader
from CustomModules.MapboxUploader import MapBoxUploader

class UpdatePowerBINOAAMaps:
    def __init__(self):
        #
        self.s3 = S3Uploader(s3_config='CustomModules/ConfigFiles/s3_config.json')
        # self.mapbox = MapBoxUploader(mapbox_config_path="CustomModules/ConfigFiles/mapbox_config.json")
        print('Hello World')

if __name__ == "__main__":
    UpdatePowerBINOAAMaps()