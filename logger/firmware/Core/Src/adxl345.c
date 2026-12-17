#include "adxl345.h"
#include "gpio.h"
#include <math.h>
#include <string.h>
static I2C_HandleTypeDef hi2c2;
#define ADXL_ADDR (0x53<<1)
static float rms_acc=0; static int rms_n=0; static float rms_out=0;
bool Adxl345_Init(void){
    __HAL_RCC_I2C2_CLK_ENABLE();
    GPIO_InitTypeDef g={0}; g.Mode=GPIO_MODE_AF_OD; g.Pull=GPIO_PULLUP;
    g.Speed=GPIO_SPEED_FREQ_HIGH; g.Alternate=GPIO_AF4_I2C2;
    g.Pin=I2C_SCL_PIN; HAL_GPIO_Init(I2C_SCL_PORT,&g);
    g.Pin=I2C_SDA_PIN; HAL_GPIO_Init(I2C_SDA_PORT,&g);
    hi2c2.Instance=I2C2;
    hi2c2.Init.Timing=0x00B07DB5; /* ~400 кГц при 160 МГц, сверить в CubeMX */
    hi2c2.Init.OwnAddress1=0; hi2c2.Init.AddressingMode=I2C_ADDRESSINGMODE_7BIT;
    hi2c2.Init.DualAddressMode=I2C_DUALADDRESS_DISABLE;
    hi2c2.Init.OwnAddress2=0; hi2c2.Init.GeneralCallMode=I2C_GENERALCALL_DISABLE;
    hi2c2.Init.NoStretchMode=I2C_NOSTRETCH_DISABLE;
    if(HAL_I2C_Init(&hi2c2)!=HAL_OK) return false;
    uint8_t id=0;
    if(HAL_I2C_Mem_Read(&hi2c2,ADXL_ADDR,0x00,1,&id,1,50)!=HAL_OK||id!=0xE5)
        return false; /* датчика нет - честное NA в логе */
    uint8_t cfg[2];
    cfg[0]=0x2C; cfg[1]=0x0A; /* 100 Гц */
    HAL_I2C_Master_Transmit(&hi2c2,ADXL_ADDR,cfg,2,50);
    cfg[0]=0x31; cfg[1]=0x0B; /* +-16g, полное разрешение */
    HAL_I2C_Master_Transmit(&hi2c2,ADXL_ADDR,cfg,2,50);
    cfg[0]=0x2D; cfg[1]=0x08; /* измерение включено */
    HAL_I2C_Master_Transmit(&hi2c2,ADXL_ADDR,cfg,2,50);
    return true;
}
void Adxl345_Process(float *rms_g){
    uint8_t d[6];
    if(HAL_I2C_Mem_Read(&hi2c2,ADXL_ADDR,0x32,1,d,6,20)!=HAL_OK) return;
    float x=(int16_t)((d[1]<<8)|d[0])*0.0039f;
    float y=(int16_t)((d[3]<<8)|d[2])*0.0039f;
    float z=(int16_t)((d[5]<<8)|d[4])*0.0039f;
    float mag2=x*x+y*y+z*z;
    rms_acc+=mag2; rms_n++;
    if(rms_n>=10){ rms_out=sqrtf(rms_acc/rms_n); rms_acc=0; rms_n=0; }
    *rms_g=rms_out;
}
